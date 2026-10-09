"""Instagram/Facebook/WhatsApp through Zernio: linking accounts, pulling DMs, replying,
the signed webhook, follow-ups, and per-business publishing -- against a fake Zernio.

Nothing here reaches the network: every ZernioClient goes through httpx.MockTransport.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

import config
from business.profile import DEMO_BUSINESS
from channels.zernio_inbox import ZernioMessenger, sync_connection
from core import claude, clock
from crm import connections, contacts, conversations, followups
from crm.repo import JsonRepo
from crm.tables import CONNECTIONS, CONTACTS, CONVERSATIONS, MESSAGES, NOTIFICATIONS
from integrations import zernio_api
from integrations.zernio_api import ZernioClient
from tests.conftest import NOW, FakeClaude, response, text

ACCOUNT = "acc_ig_1"
PROFILE = "prof_1"


def iso(dt):
    return clock.iso(dt)


class FakeZernio:
    """Just enough of Zernio's API, recording what we sent."""

    def __init__(self):
        self.sent: list[dict] = []
        self.profiles_created = 0
        self.conversations = [{"id": "zc_1", "accountId": ACCOUNT, "platform": "instagram",
                               "participantId": "ig_user_9", "participantName": "maya.k",
                               "updatedTime": iso(NOW)}]
        self.messages = {"zc_1": [
            {"id": "m_old", "message": "hi from last month", "senderId": "ig_user_9", "senderName": "maya.k",
             "direction": "incoming", "createdAt": iso(NOW - timedelta(days=30))},
            {"id": "m_ours", "message": "Thanks for reaching out!", "senderId": ACCOUNT, "direction": "outgoing",
             "createdAt": iso(NOW - timedelta(days=30) + timedelta(minutes=5)), "sentVia": "human"},
            {"id": "m_new", "message": "Are you open Saturday?", "senderId": "ig_user_9", "senderName": "maya.k",
             "direction": "incoming", "createdAt": iso(NOW - timedelta(minutes=2))},
        ]}
        self.status_override: int | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.status_override:
            return httpx.Response(self.status_override, json={"error": "nope"})
        path, method = request.url.path, request.method
        if path.endswith("/v1/profiles") and method == "POST":
            self.profiles_created += 1
            return httpx.Response(200, json={"profile": {"_id": PROFILE, "name": json.loads(request.content)["name"]}})
        if path.endswith("/v1/accounts"):
            return httpx.Response(200, json={"accounts": [
                {"_id": ACCOUNT, "platform": "instagram", "username": "wren.co", "isActive": True,
                 "profileId": {"_id": PROFILE}, "permissions": ["instagram_business_manage_messages"]},
                {"_id": "acc_other", "platform": "instagram", "username": "someone.else", "isActive": True,
                 "profileId": {"_id": "prof_other"}}]})
        if "/v1/connect/" in path:
            assert request.url.params["profileId"] == PROFILE
            return httpx.Response(200, json={"authUrl": "https://zernio.example/oauth?state=x"})
        if path.endswith("/v1/inbox/conversations"):
            return httpx.Response(200, json={"data": self.conversations, "pagination": {"hasMore": False}})
        if "/messages" in path and method == "GET":
            cid = path.split("/")[-2]
            assert request.url.params["accountId"] == ACCOUNT
            return httpx.Response(200, json={"messages": self.messages.get(cid, []), "pagination": {"hasMore": False}})
        if "/messages" in path and method == "POST":
            body = json.loads(request.content)
            self.sent.append({"conversation": path.split("/")[-2], **body, "key": request.headers.get("Idempotency-Key")})
            return httpx.Response(200, json={"messageId": f"sent_{len(self.sent)}"})
        return httpx.Response(404, json={"error": "unknown"})


@pytest.fixture
def zernio(monkeypatch):
    fake = FakeZernio()
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_test")
    zernio_api.set_transport_for_tests(httpx.MockTransport(fake.handler))
    yield fake
    zernio_api.set_transport_for_tests(None)


@pytest.fixture
def repo():
    return JsonRepo(DEMO_BUSINESS["id"])


def linked(repo, **over):
    return connections.upsert(repo, "zernio", "instagram", status="connected", mode="live", external_profile_id=PROFILE,
                              external_account_id=ACCOUNT, handle="wren.co", inbox_enabled=True,
                              auto_reply=over.pop("auto_reply", True), **over)


# --- the client ---------------------------------------------------------------------------------

def test_client_errors_are_readable(zernio):
    zernio.status_override = 402
    with pytest.raises(zernio_api.ZernioError) as e:
        ZernioClient().post_analytics("p1")
    assert "plan" in e.value.message
    zernio.status_override = 403
    with pytest.raises(zernio_api.ZernioError) as e:
        ZernioClient().accounts()
    assert "Reconnect" in e.value.message


def test_profile_creation_is_gated(zernio, monkeypatch):
    with pytest.raises(zernio_api.ZernioError):
        ZernioClient().create_profile("Wren")
    assert zernio.profiles_created == 0
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", True)
    assert ZernioClient().create_profile("Wren")["_id"] == PROFILE


# --- linking ---------------------------------------------------------------------------------------

def test_linking_an_account_end_to_end(zernio, repo, monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", True)
    url = connections.start_link(repo, "instagram", business_name="Wren & Co", redirect_url="http://x/cb")
    assert url.startswith("https://zernio.example/oauth")
    assert repo.list(CONNECTIONS)[0]["status"] == "pending"
    linked_rows = connections.refresh(repo)
    assert [r["handle"] for r in linked_rows] == ["wren.co"]          # only this profile's account
    row = repo.list(CONNECTIONS)[0]
    assert row["status"] == "connected" and row["external_account_id"] == ACCOUNT and row["inbox_enabled"]
    assert connections.live_accounts(repo) == {"instagram": {"_id": ACCOUNT, "username": "wren.co", "platform": "instagram"}}
    # A second link reuses the same Zernio profile.
    connections.start_link(repo, "facebook", business_name="Wren & Co", redirect_url="http://x/cb")
    assert zernio.profiles_created == 1


def test_connections_api(zernio, monkeypatch):
    import app as app_module
    client = TestClient(app_module.app)
    got = client.get("/api/connections").json()
    ig = next(p for p in got["platforms"] if p["platform"] == "instagram")
    assert ig["available"] and ig["status"] == "not_connected"
    ads = next(p for p in got["platforms"] if p["platform"] == "google_ads")
    assert not ads["available"] and "developer token" in ads["unavailable_reason"]
    r = client.post("/api/connections/instagram/start")
    assert r.status_code == 409 and "ZERNIO_ALLOW_PROFILE_CREATE" in r.json()["detail"]
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", True)
    assert client.post("/api/connections/instagram/start").json()["auth_url"].startswith("https://zernio.example")
    back = client.get("/api/connections/zernio/callback", params={"platform": "instagram"}, follow_redirects=False)
    assert back.status_code == 303 and back.headers["location"].endswith("connected=instagram")
    conn = next(p for p in client.get("/api/connections").json()["platforms"] if p["platform"] == "instagram")["connection"]
    assert conn["status"] == "connected"
    assert client.patch(f"/api/connections/{conn['id']}", json={"auto_reply": True}).json()["auto_reply"] is True
    test = client.post("/api/connections/whatsapp/test-mode").json()
    assert test["mode"] == "test" and test["status"] == "connected"


# --- reading and answering DMs ------------------------------------------------------------------

def test_sync_files_dms_and_only_answers_fresh_ones(zernio, repo, isolated):
    claude.set_client(FakeClaude(response(text("Yes, 9 till 1 on Saturdays. Want me to book you in?"))))
    conn = linked(repo)
    result = sync_connection(repo, conn)
    assert result == {"ok": True, "conversations": 1, "filed": 3}
    conv = repo.list(CONVERSATIONS)[0]
    assert conv["channel"] == "instagram_dm" and conv["external_id"] == "zc_1"
    msgs = conversations.messages(repo, conv["id"])
    assert [(m["author"], m["body"][:12]) for m in msgs] == [
        ("customer", "hi from last"), ("staff", "Thanks for r"), ("customer", "Are you open"), ("ai", "Yes, 9 till ")]
    contact = repo.get(CONTACTS, conv["contact_id"])
    assert contact["name"] == "maya.k" and contact["source"] == "instagram_dm"
    # The month-old message got no AI reply; the fresh one did, sent through the dry run.
    assert isolated.messenger.sent == [{"conversation_id": conv["id"], "channel": "instagram_dm",
                                         "text": "Yes, 9 till 1 on Saturdays. Want me to book you in?"}]
    # Running again files nothing twice.
    assert sync_connection(repo, repo.get(CONNECTIONS, conn["id"]))["filed"] == 0


def test_no_auto_reply_unless_switched_on(zernio, repo, isolated):
    claude.set_client(FakeClaude())          # would fail if called
    conn = linked(repo, auto_reply=False)
    sync_connection(repo, conn)
    assert isolated.messenger.sent == [] and repo.count(MESSAGES, {"author": "ai"}) == 0


def test_the_zernio_messenger_sends_with_an_idempotency_key(zernio, repo):
    conn = linked(repo)
    contact, _ = contacts.find_or_create(repo, channel="instagram_dm", external_id="u1", display_name="u1", source="instagram_dm")
    conv = conversations.start(repo, contact_id=contact["id"], channel="instagram_dm", external_id="zc_1",
                               connection_id=conn["id"])
    result = ZernioMessenger().send(conv, "Hello there", connection=conn)
    assert result.delivery == "sent" and result.external_id == "sent_1"
    assert zernio.sent[0]["accountId"] == ACCOUNT and zernio.sent[0]["message"] == "Hello there" and zernio.sent[0]["key"]
    zernio.status_override = 500
    assert ZernioMessenger().send(conv, "again", connection=conn).delivery == "failed"


# --- the webhook -----------------------------------------------------------------------------------

def _signed(body: dict, secret: str):
    raw = json.dumps(body).encode()
    return raw, hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def test_webhook_checks_its_secret_and_signature_then_files_the_conversation(zernio, repo, monkeypatch):
    import app as app_module
    monkeypatch.setattr(config, "ZERNIO_WEBHOOK_SECRET", "s3cret-value")
    claude.set_client(FakeClaude(response(text("Hi Maya!"))))
    linked(repo)
    client = TestClient(app_module.app)
    event = {"id": "evt_1", "event": "message.received", "account": {"accountId": ACCOUNT, "profileId": PROFILE},
             "conversation": {"id": "zc_1"}, "message": {"id": "m_new", "text": "Are you open Saturday?"}}
    raw, sig = _signed(event, "s3cret-value")
    assert client.post("/hooks/zernio/wrong", content=raw, headers={"X-Zernio-Signature": sig}).status_code == 404
    assert client.post("/hooks/zernio/s3cret-value", content=raw, headers={"X-Zernio-Signature": "bad"}).status_code == 401
    ok = client.post("/hooks/zernio/s3cret-value", content=raw, headers={"X-Zernio-Signature": sig})
    assert ok.status_code == 200 and ok.json()["filed"] == 3
    again = client.post("/hooks/zernio/s3cret-value", content=raw, headers={"X-Zernio-Signature": sig})
    assert again.json()["duplicate"] is True
    assert repo.count(MESSAGES, {"author": "ai"}) == 1


def test_webhook_is_off_without_a_secret(repo):
    import app as app_module
    r = TestClient(app_module.app).post("/hooks/zernio/anything", content=b"{}")
    assert r.status_code == 404


# --- follow-ups --------------------------------------------------------------------------------------

def _dm(repo, conn=None, **over):
    contact, _ = contacts.find_or_create(repo, channel="instagram_dm", external_id="u7", display_name="Jo Bloggs",
                                         source="instagram_dm")
    conv = conversations.start(repo, contact_id=contact["id"], channel="instagram_dm", external_id="zc_7",
                               connection_id=(conn or {}).get("id"))
    conversations.add_inbound(repo, conv, "Do you do evening sessions?")
    conv = repo.get(CONVERSATIONS, conv["id"])
    conversations.add_outbound(repo, conv, "We do! Which night suits?", author="ai", delivery="dryrun")
    return repo.get(CONVERSATIONS, conv["id"]), contact


def test_a_quiet_customer_gets_two_nudges_then_a_task(repo, isolated, monkeypatch):
    conv, contact = _dm(repo)
    followups.schedule_after_ai_reply(repo, conv, "We do! Which night suits?")
    conv = repo.get(CONVERSATIONS, conv["id"])
    assert clock.parse(conv["next_followup_at"]) == NOW + timedelta(hours=4)
    assert followups.run_due(repo, conv, {"id": None}).startswith("sent")
    after = repo.get(CONVERSATIONS, conv["id"])
    assert after["followups_sent"] == 1 and clock.parse(after["next_followup_at"]) == NOW + timedelta(hours=20)
    assert "Just checking in Jo" in conversations.messages(repo, conv["id"])[-1]["body"]
    # 23.5 hours on, the second nudge would land in the last half hour: it retires instead...
    monkeypatch.setattr(clock, "_frozen", NOW + timedelta(hours=24, minutes=5))
    assert followups.run_due(repo, after, {"id": None}) == "retired"
    # ...and the owner gets a task to call.
    assert repo.list(NOTIFICATIONS)[0]["title"] == "Jo Bloggs went quiet"


def test_no_nudge_once_they_reply_or_book(repo):
    conv, contact = _dm(repo)
    followups.schedule_after_ai_reply(repo, conv, "Which night suits?")
    conversations.add_inbound(repo, repo.get(CONVERSATIONS, conv["id"]), "Thursday")
    assert repo.get(CONVERSATIONS, conv["id"])["next_followup_at"] is None     # a reply cancels the nudge
    assert followups.run_due(repo, repo.get(CONVERSATIONS, conv["id"]), None) == "gone"
    contacts.update(repo, contact["id"], {"stage": "booked"})
    followups.schedule_after_ai_reply(repo, repo.get(CONVERSATIONS, conv["id"]), "See you then?")
    assert repo.get(CONVERSATIONS, conv["id"])["next_followup_at"] is None


def test_follow_up_speaks_their_language(repo):
    assert followups.text_for({"name": "Arjun Mehta", "language": "hi"}, 0).startswith("नमस्ते Arjun")
    assert followups.text_for({"name": "Jess (test)", "language": "en"}, 1).startswith("Last nudge from me!")


# --- worker and publishing ----------------------------------------------------------------------------

def test_the_worker_only_touches_allowed_businesses(repo, monkeypatch):
    from crm import worker
    other = JsonRepo("ct-overnight-test-1")
    for r in (repo, other):
        c, _ = _dm(r)
        r.update(CONVERSATIONS, c["id"], next_followup_at=iso(NOW - timedelta(minutes=1)))
    monkeypatch.setattr(config, "CRM_WORKER_BUSINESS_PREFIX", "ct-overnight-")
    assert worker.sweep_followups() == 1
    assert repo.list(CONVERSATIONS)[0]["followups_sent"] == 0             # the demo agency was left alone
    assert other.list(CONVERSATIONS)[0]["followups_sent"] == 1


def test_posts_go_to_the_businesses_own_linked_accounts(repo, monkeypatch):
    import publishing
    from publishing.zernio import ZernioPublisher
    base = ZernioPublisher(api_key="sk_test", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    base._accounts = {"instagram": {"_id": "shared", "username": "caretide123"}}
    publishing.set_publisher(base)
    assert publishing.get_publisher_for(repo.business_id) is base            # nothing linked: shared account
    linked(repo)
    mine = publishing.get_publisher_for(repo.business_id)
    assert mine.accounts() == {"instagram": {"_id": ACCOUNT, "username": "wren.co", "platform": "instagram"}}
    assert base.accounts()["instagram"]["_id"] == "shared"                     # the shared one is untouched
    monkeypatch.setattr(config, "ZERNIO_SHARED_ACCOUNT_FALLBACK", False)
    assert publishing.get_publisher_for("someone-else").accounts() == {}
    publishing.set_publisher(None)



def test_an_ai_question_on_instagram_books_a_follow_up(zernio, repo):
    claude.set_client(FakeClaude(response(text("Yes, 9 till 1 on Saturdays. Want me to book you in?"))))
    sync_connection(repo, linked(repo))
    conv = repo.list(CONVERSATIONS)[0]
    assert clock.parse(conv["next_followup_at"]) == NOW + timedelta(hours=4)
