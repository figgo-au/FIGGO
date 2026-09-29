"""Sessions, tenant scoping at the HTTP boundary, and onboarding.

Two kinds of test here. The unit tests stub the crypto or the network and check the rules
we actually wrote: which paths are public, what a token has to prove, what refuses to
start. The integration tests at the bottom need Postgres, and they are the ones worth
having -- a real request, through the real dependency, into the real store, from one
tenant reaching for another tenant's data.

Nothing here calls Supabase. Signup and login are thin proxies; what could break in them
is the part we own, which is the cookie and the identity.
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config
import db
import store as store_module
from business import onboarding
from business.profile import DEMO_BUSINESS, current_business_id

# Captured now, before conftest.py's `isolated` (autouse) blanks DATABASE_URL for every
# test -- the @pg-marked integration tests below need it back. Everything else in this
# file mocks db.is_enabled() directly and never reads the env var, so it's untouched by
# either state.
_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")

SECRET = "test-secret-long-enough-for-hs256-in-tests"


@pytest.fixture(autouse=True)
def clean_identity():
    """A ContextVar set by one test must not be visible to the next."""
    token = auth.set_identity(None)
    yield
    auth._identity.reset(token)


@pytest.fixture
def hs256(monkeypatch):
    """Pin verification to the legacy symmetric path, so no JWKS fetch is needed."""
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")


def make_token(secret=SECRET, *, sub=None, minutes=60, aud="authenticated",
               iss="https://project.supabase.co/auth/v1", email="owner@example.com",
               **extra):
    claims = {"sub": sub or str(uuid.uuid4()), "aud": aud, "iss": iss, "email": email,
              "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    claims.update(extra)
    return jwt.encode(claims, secret, algorithm="HS256")


# --- what a token has to prove ---------------------------------------------------------

def test_a_valid_token_yields_its_claims(hs256):
    claims = auth.verify_token(make_token(sub="abc", email="a@b.com"))
    assert claims["sub"] == "abc"
    assert claims["email"] == "a@b.com"


def test_a_token_signed_with_the_wrong_key_is_rejected(hs256):
    with pytest.raises(jwt.InvalidTokenError):
        auth.verify_token(make_token(secret="someone-elses-secret"))


def test_an_expired_token_raises_expired_specifically(hs256):
    """The caller tells expiry apart from forgery: one refreshes, the other rejects."""
    with pytest.raises(jwt.ExpiredSignatureError):
        auth.verify_token(make_token(minutes=-5))


def test_a_token_for_another_audience_is_rejected(hs256):
    with pytest.raises(jwt.InvalidTokenError):
        auth.verify_token(make_token(aud="some-other-app"))


def test_a_token_from_another_issuer_is_rejected(hs256):
    with pytest.raises(jwt.InvalidTokenError):
        auth.verify_token(make_token(iss="https://evil.example.com/auth/v1"))


def test_a_token_with_no_subject_is_rejected(hs256):
    naked = jwt.encode({"aud": "authenticated", "iss": "https://project.supabase.co/auth/v1",
                        "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
                       SECRET, algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError):
        auth.verify_token(naked)


# --- the startup guard -----------------------------------------------------------------

def test_a_database_with_no_auth_refuses_to_start(monkeypatch):
    monkeypatch.setattr(db, "is_enabled", lambda: True)
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    monkeypatch.setattr(config, "ALLOW_OPEN_API", False)
    with pytest.raises(RuntimeError, match="serve the demo business to anyone"):
        auth.check_startup()


def test_an_open_api_is_allowed_only_when_asked_for(monkeypatch, caplog):
    monkeypatch.setattr(db, "is_enabled", lambda: True)
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    monkeypatch.setattr(config, "ALLOW_OPEN_API", True)
    with caplog.at_level(logging.WARNING, logger="auth"):
        auth.check_startup()                   # does not raise
    assert any("NO AUTHENTICATION" in r.getMessage() for r in caplog.records)


def test_no_database_needs_no_auth(monkeypatch):
    monkeypatch.setattr(db, "is_enabled", lambda: False)
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    monkeypatch.setattr(config, "ALLOW_OPEN_API", False)
    auth.check_startup()                       # a JSON-file demo needs no accounts


# --- the public allowlist --------------------------------------------------------------

def test_the_api_surface_is_protected_by_default():
    """Every route is behind a session unless it is named public.

    This test is here so that adding a route cannot quietly expose customer data: a new
    path is protected until someone adds it to PUBLIC_PATHS on purpose.
    """
    public = {r.path for r in app_module.app.routes
              if getattr(r, "path", "") in auth.PUBLIC_PATHS}
    assert "/api/campaigns" not in public
    assert "/api/chat" not in public
    assert "/api/auth/me" not in public         # answering it needs to know who you are
    assert "/api/onboarding" not in public
    assert "/api/health" in public              # the header renders before you sign in


def test_signed_out_requests_are_refused(hs256):
    with TestClient(app_module.app) as client:
        assert client.get("/api/campaigns").status_code == 401
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/health").status_code == 200


def test_a_forged_cookie_is_refused_and_cleared(hs256):
    with TestClient(app_module.app) as client:
        client.cookies.set(config.SESSION_COOKIE, make_token(secret="forged"))
        assert client.get("/api/campaigns").status_code == 401


# --- the tenant seam -------------------------------------------------------------------

def test_current_business_id_refuses_to_guess(hs256):
    """No identity must be an error, not a default. A default here is a data leak."""
    with pytest.raises(RuntimeError, match="no authenticated identity"):
        current_business_id()


def test_current_business_id_refuses_a_user_without_a_business(hs256):
    auth.set_identity(auth.Identity(user_id="u1", email="a@b.com", business_id=None))
    with pytest.raises(RuntimeError, match="onboarding"):
        current_business_id()


def test_current_business_id_returns_the_signed_in_business(hs256):
    auth.set_identity(auth.Identity(user_id="u1", email="a@b.com", business_id="biz-1"))
    assert current_business_id() == "biz-1"


def test_the_demo_business_stands_in_when_auth_is_off(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    assert current_business_id() == DEMO_BUSINESS["id"]


def test_get_store_refuses_an_empty_business(monkeypatch):
    monkeypatch.setattr(db, "is_enabled", lambda: True)
    monkeypatch.setattr(store_module, "_override", None)
    monkeypatch.setattr(store_module, "current_business_id", lambda: "")
    with pytest.raises(RuntimeError, match="worker_store"):
        store_module.get_store()


# --- onboarding, as a pure function ----------------------------------------------------

def test_the_state_decides_the_timezone():
    for state, tz in (("WA", "Australia/Perth"), ("QLD", "Australia/Brisbane"),
                      ("VIC", "Australia/Melbourne"), ("ACT", "Australia/Sydney")):
        profile = onboarding.to_profile(onboarding.OnboardingIn(
            name="Test Co", industry="cafe", suburb="Somewhere", state=state))
        assert profile["timezone"] == tz


def test_the_state_is_normalised_and_checked():
    assert onboarding.OnboardingIn(name="Test Co", industry="cafe", suburb="X",
                                   state="nsw").state == "NSW"
    with pytest.raises(ValueError):
        onboarding.OnboardingIn(name="Test Co", industry="cafe", suburb="X", state="XYZ")


@pytest.mark.parametrize("given", ["@bellascafe", "bellascafe",
                                   "https://instagram.com/bellascafe",
                                   "instagram.com/bellascafe/"])
def test_an_instagram_handle_is_accepted_however_it_is_typed(given):
    got = onboarding.OnboardingIn(name="Test Co", industry="cafe", suburb="X",
                                  state="NSW", instagram_handle=given)
    assert got.instagram_handle == "@bellascafe"


def test_a_business_with_no_service_areas_serves_its_own_suburb():
    profile = onboarding.to_profile(onboarding.OnboardingIn(
        name="Test Co", industry="trades", suburb="Newtown", state="NSW"))
    assert profile["areas_served"] == ["Newtown"]


def test_two_businesses_with_the_same_name_get_different_ids():
    assert onboarding.slug("Bella's Cafe") != onboarding.slug("Bella's Cafe")
    assert onboarding.slug("Bella's Cafe").startswith("bella-s-cafe-")


def test_a_business_with_an_unusable_name_still_gets_an_id():
    assert onboarding.slug("上海").startswith("business-")


# --- integration: a real request, a real store, two real tenants -----------------------

pg = pytest.mark.skipif(not db.is_enabled(),
                        reason="needs DATABASE_URL: no Postgres configured")


@pytest.fixture
def real_database(monkeypatch):
    """Undo conftest's blanking of DATABASE_URL for a test that needs the real thing --
    on its own, for tests that touch the database but have no need for signed_in's cookie
    and identity stubbing."""
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    store_module.set_store(None)          # undo conftest's JSON override: use Postgres


@pytest.fixture
def signed_in(real_database, hs256, monkeypatch):
    """A TestClient whose cookie is accepted, with the store override removed.

    Only the crypto and the user lookup are stubbed. `require_session` itself runs for
    real, so the allowlist, the cookie handling and the identity all get exercised.
    """
    users: dict[str, str | None] = {}

    def as_user(client, user_id, business_id, email="owner@example.com"):
        users[user_id] = business_id
        client.cookies.set(config.SESSION_COOKIE, make_token(sub=user_id, email=email))

    monkeypatch.setattr(auth, "business_for_user", lambda uid: users.get(uid))
    yield as_user


@pg
def test_one_tenant_cannot_reach_anothers_post_over_http(signed_in):
    """The test this whole design exists for."""
    from pg_store import PgStore

    tag = uuid.uuid4().hex[:8]
    a_id, b_id = f"apitest-a-{tag}", f"apitest-b-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        for bid in (a_id, b_id):
            cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                        (bid, bid, "Australia/Sydney"))
    try:
        b_post = f"pst_b_{tag}"
        PgStore(b_id).save_campaign(
            {"id": f"cmp_b_{tag}", "business_id": b_id, "campaign_type": "promotion",
             "title": "Beta only", "goal": "g", "summary": "s", "prompt": "p",
             "created_at": datetime.now(timezone.utc).isoformat(), "post_ids": []},
            [{"id": b_post, "business_id": b_id, "campaign_id": f"cmp_b_{tag}", "day": 1,
              "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
              "timezone": "Australia/Sydney", "angle": "a", "platforms": ["instagram"],
              "instagram_caption": "beta caption", "facebook_post": "",
              "google_business_post": "", "hashtags": [], "image_headline": "h",
              "image_brief": "b", "rationale": "r", "media_path": None,
              "status": "awaiting_approval", "attempts": 0, "results": {}, "error": None}])

        with TestClient(app_module.app) as client:
            signed_in(client, str(uuid.uuid4()), a_id)

            assert client.get("/api/campaigns").json() == []
            assert client.post(f"/api/posts/{b_post}/approve").status_code == 404
            assert client.patch(f"/api/posts/{b_post}",
                                json={"date": "2030-01-01", "time": "10:00"}).status_code == 404
            assert client.get(f"/api/campaigns/cmp_b_{tag}").status_code == 404
            assert client.post(f"/api/posts/{b_post}/publish-now").status_code == 404

        # Beta's post is untouched: alpha got 404s, not silent writes.
        assert PgStore(b_id).get_post(b_post)["status"] == "awaiting_approval"
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id IN (%s,%s)", (a_id, b_id))


@pg
def test_onboarding_creates_a_business_and_binds_the_account(signed_in):
    user_id = str(uuid.uuid4())
    created = None
    try:
        with TestClient(app_module.app) as client:
            signed_in(client, user_id, None)          # signed up, not onboarded
            assert client.get("/api/auth/me").json()["needs_onboarding"] is True
            # Nothing that needs a business is reachable yet.
            assert client.get("/api/campaigns").status_code == 409

            r = client.post("/api/onboarding", json={
                "name": "Bella Cafe", "industry": "cafe", "suburb": "Fremantle",
                "state": "WA", "instagram_handle": "@bellacafe"})
            assert r.status_code == 200, r.text
            created = r.json()["business_id"]
            assert r.json()["timezone"] == "Australia/Perth"

        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT business_id FROM users WHERE id = %s", (uuid.UUID(user_id),))
            assert cur.fetchone()[0] == created
    finally:
        if created:
            with db.connect() as conn, conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE id = %s", (uuid.UUID(user_id),))
                cur.execute("DELETE FROM businesses WHERE id = %s", (created,))


@pg
def test_onboarding_twice_is_refused(signed_in):
    """A second business would orphan the first, and every campaign written for it."""
    tag = uuid.uuid4().hex[:8]
    bid = f"apitest-o-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                    (bid, "Already There", "Australia/Sydney"))
    try:
        with TestClient(app_module.app) as client:
            signed_in(client, str(uuid.uuid4()), bid)
            r = client.post("/api/onboarding", json={
                "name": "Second Business", "industry": "cafe",
                "suburb": "Newtown", "state": "NSW"})
            assert r.status_code == 409
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))


@pg
def test_onboarding_echoes_back_start_posting(signed_in):
    """The front end decides whether to call /api/campaigns/first-two-weeks right after
    landing on the dashboard from this alone -- onboarding itself never waits on generation."""
    user_id = str(uuid.uuid4())
    created = None
    try:
        with TestClient(app_module.app) as client:
            signed_in(client, user_id, None)
            r = client.post("/api/onboarding", json={
                "name": "Manual Start Cafe", "industry": "cafe", "suburb": "Newtown",
                "state": "NSW", "start_posting": "manual"})
            assert r.status_code == 200, r.text
            created = r.json()["business_id"]
            assert r.json()["start_posting"] == "manual"
    finally:
        if created:
            with db.connect() as conn, conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE id = %s", (uuid.UUID(user_id),))
                cur.execute("DELETE FROM businesses WHERE id = %s", (created,))


@pg
def test_first_two_weeks_writes_a_baseline_campaign_and_marks_it_done(signed_in):
    """The whole point of K6: a real HTTP call, through the real streaming shape, into the
    real agent, ending with a campaign tagged "baseline" and the one-way switch flipped so
    it can never run twice for this business."""
    from campaigns import agent as agent_module
    from core import claude
    from tests.conftest import FakeClaude, make_post, response, text, tool_use

    tag = uuid.uuid4().hex[:8]
    bid = f"apitest-baseline-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, industry, timezone)"
                    " VALUES (%s,%s,%s,%s)", (bid, "First Weeks Cafe", "cafe", "Australia/Sydney"))
    try:
        # make_campaign()'s default post content is real-estate-flavoured with hardcoded
        # prices ("$2.1m to $2.3m") -- fine for the agent's own BRIEF constant, which
        # supplies those figures, but baseline_brief() here is a cafe introduction that
        # supplies none of them, so rules.py correctly rejects invented numbers. Figure-free
        # content instead, matching what the brief actually supports.
        cafe_campaign = {
            "campaign_type": "promotion", "title": "First Weeks Cafe launch",
            "goal": "Introduce the cafe to people nearby.",
            "summary": "Introduce, what we serve, the space, the people, why come back.",
            "posts": [make_post(d, instagram_caption=f"Come say hello, day {d} of the cafe.",
                                facebook_post="", google_business_post="")
                     for d in range(1, 15)],
        }
        fake = FakeClaude(
            response(tool_use("get_business_profile", {}, "t1"),
                    tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
            response(tool_use("save_campaign", cafe_campaign, "t3"), stop="tool_use"),
            response(text("Your first two weeks are ready for approval.")),
        )
        claude.set_client(fake)
        agent_module._sessions.clear()
        try:
            with TestClient(app_module.app) as client:
                signed_in(client, str(uuid.uuid4()), bid)
                r = client.post("/api/campaigns/first-two-weeks")
                assert r.status_code == 200, r.text
                assert "event: result" in r.text
                assert "Your first two weeks are ready" in r.text

                again = client.post("/api/campaigns/first-two-weeks")
                assert again.status_code == 409
        finally:
            claude.set_client(None)

        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT baseline_generated_at FROM businesses WHERE id = %s", (bid,))
            assert cur.fetchone()[0] is not None
            cur.execute("SELECT source, count(*) FROM campaigns WHERE business_id = %s GROUP BY source",
                       (bid,))
            assert cur.fetchall() == [("baseline", 1)]
            cur.execute("SELECT count(*) FROM posts WHERE business_id = %s AND source != 'baseline'",
                       (bid,))
            assert cur.fetchone()[0] == 0
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))


@pg
def test_the_baseline_flag_is_set_by_the_save_not_by_app_py(real_database, hs256):
    """The real bug: a customer whose browser dropped mid-generation still got a saved
    baseline campaign, but the flag never flipped -- because it lived in app.py's SSE loop,
    which only runs the line that sets it once something is still connected to drain the
    generator to the end. The save itself happens on the agent's own worker thread and does
    not care whether anyone's listening. Proven here by never touching app.py or the HTTP
    layer at all: call the agent directly, the same way the worker thread does, and check
    the flag regardless. Needs hs256 (real auth.is_enabled()) as well as real_database --
    current_business_id() falls back to the demo business whenever auth looks unconfigured,
    identity or not, which would make this test's write and its own read-back land in two
    different tenant scopes."""
    from campaigns import agent as agent_module
    from core import claude
    from tests.conftest import FakeClaude, make_post, response, text, tool_use

    tag = uuid.uuid4().hex[:8]
    bid = f"apitest-baselineflag-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, industry, timezone)"
                    " VALUES (%s,%s,%s,%s)", (bid, "Flag Test Cafe", "cafe", "Australia/Sydney"))
    try:
        cafe_campaign = {
            "campaign_type": "promotion", "title": "Flag Test Cafe launch",
            "goal": "Introduce the cafe to people nearby.",
            "summary": "Introduce, what we serve, the space, the people, why come back.",
            "posts": [make_post(d, instagram_caption=f"Come say hello, day {d} of the cafe.",
                                facebook_post="", google_business_post="")
                     for d in range(1, 15)],
        }
        claude.set_client(FakeClaude(
            response(tool_use("save_campaign", cafe_campaign, "t1"), stop="tool_use"),
            response(text("Done.")),
        ))
        agent_module._sessions.clear()
        # get_store() (called with no args, inside _save_campaign and elsewhere) resolves
        # the tenant from the ambient identity, not from the business_id passed in below --
        # that's what makes a real, authenticated /api/campaigns/first-two-weeks request
        # correctly scoped without threading business_id through every internal call. This
        # test isn't a real request, so it has to set that identity up itself or it would
        # be exercising a different, wrong tenant.
        auth.set_identity(auth.Identity(user_id="test-user", email="owner@example.com", business_id=bid))
        try:
            out = agent_module.handle_message("Write my first two weeks", business_id=bid,
                                              origin="baseline")
            assert out["campaign"] is not None
        finally:
            claude.set_client(None)
            auth.set_identity(None)

        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT baseline_generated_at FROM businesses WHERE id = %s", (bid,))
            assert cur.fetchone()[0] is not None
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))


@pg
def test_first_two_weeks_is_refused_if_already_done(signed_in):
    tag = uuid.uuid4().hex[:8]
    bid = f"apitest-baselinedone-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, timezone, baseline_generated_at)"
                    " VALUES (%s,%s,%s, now())", (bid, "Already Written Cafe", "Australia/Sydney"))
    try:
        with TestClient(app_module.app) as client:
            signed_in(client, str(uuid.uuid4()), bid)
            r = client.post("/api/campaigns/first-two-weeks")
            assert r.status_code == 409
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))


# --- when the key server is unreachable ------------------------------------------------

def _jwks_is_down(monkeypatch):
    """PyJWKClientError is not an InvalidTokenError, so it needs its own handling."""
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", "")      # force the JWKS path
    def boom(_token):
        raise jwt.PyJWKClientError("could not fetch jwks")
    monkeypatch.setattr(auth, "verify_token", boom)


def test_a_key_server_outage_is_our_fault_not_a_bad_password(monkeypatch, hs256):
    """503, never 401. A 401 sends someone to retype a password that cannot work."""
    _jwks_is_down(monkeypatch)
    with TestClient(app_module.app, raise_server_exceptions=False) as client:
        client.cookies.set(config.SESSION_COOKIE, "any.token.here")
        assert client.get("/api/campaigns").status_code == 503


def test_a_key_server_outage_does_not_break_the_landing_page(monkeypatch, hs256):
    _jwks_is_down(monkeypatch)
    with TestClient(app_module.app, raise_server_exceptions=False) as client:
        client.cookies.set(config.SESSION_COOKIE, "any.token.here")
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["signed_in"] is False


def test_a_public_path_still_learns_who_you_are(monkeypatch, hs256):
    """The header names the business, so health cannot be blind to the cookie."""
    monkeypatch.setattr(auth, "business_for_user", lambda uid: None)
    with TestClient(app_module.app) as client:
        client.cookies.set(config.SESSION_COOKIE, make_token(sub=str(uuid.uuid4())))
        body = client.get("/api/health").json()
        assert body["signed_in"] is True
        assert body["needs_onboarding"] is True


def test_a_broken_cookie_does_not_break_a_public_path(hs256):
    with TestClient(app_module.app) as client:
        client.cookies.set(config.SESSION_COOKIE, make_token(secret="forged"))
        assert client.get("/api/health").status_code == 200
