"""Reading insights from Zernio (insights/zernio_analytics.py): GET only, every failure named.

Zernio is a FAKE here (a mock); the real service was checked by hand, read-only, on 24 Oct.
"""

from __future__ import annotations

import logging
from datetime import date

import httpx
import pytest

import config
from insights import zernio_analytics as z

# Captured at import, before conftest swaps it for a guard, so the real header-building can
# be checked against a fake httpx.
REAL_SEND = z._send


class FakeZernio:
    def __init__(self, status=200, body=None, fail: Exception | None = None, text: str | None = None):
        self.calls: list[tuple[str, str, dict]] = []
        self.status, self.body, self.fail, self.text = status, body if body is not None else {}, fail, text

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if self.fail:
            raise self.fail
        if self.text is not None:
            return httpx.Response(self.status, text=self.text)
        return httpx.Response(self.status, json=self.body)


@pytest.fixture
def fake(monkeypatch):
    f = FakeZernio(body={"posts": []})
    monkeypatch.setattr(z, "_send", f)
    return f


# --- what is asked for -------------------------------------------------------------------

def test_posts_asks_for_one_account_newest_first(fake):
    z.posts("instagram", "acct1", date(2026, 9, 24), page=2, limit=50)
    method, url, kwargs = fake.calls[0]
    assert method == "GET"
    assert url == "https://zernio.com/api/v1/analytics"
    assert kwargs["params"] == {"platform": "instagram", "accountId": "acct1", "fromDate": "2026-09-24",
                                "page": 2, "limit": 50, "sortBy": "date", "order": "desc"}


@pytest.mark.parametrize("call, path", [
    (lambda: z.post("p1"), "/analytics"),
    (lambda: z.instagram_account("a1", date(2026, 9, 24), date(2026, 10, 24)), "/analytics/instagram/account-insights"),
    (lambda: z.facebook_page("a1", date(2026, 9, 24), date(2026, 10, 24)), "/analytics/facebook/page-insights"),
])
def test_every_call_is_a_read(fake, call, path):
    call()
    method, url, _ = fake.calls[0]
    assert method == "GET" and url.endswith(path)


def test_account_insights_send_the_period(fake):
    z.instagram_account("a1", date(2026, 9, 24), date(2026, 10, 24))
    assert fake.calls[0][2]["params"] == {"accountId": "a1", "fromDate": "2026-09-24", "toDate": "2026-10-24"}


def test_the_real_send_uses_the_key_as_a_bearer_token(monkeypatch):
    seen = {}

    def fake_request(method, url, **kwargs):
        seen.update(method=method, url=url, **kwargs)
        return httpx.Response(200, json={})

    monkeypatch.setattr(z.httpx, "request", fake_request)
    REAL_SEND("GET", "https://zernio.com/api/v1/analytics", params={"postId": "p1"})
    assert seen["method"] == "GET"
    assert seen["headers"] == {"Authorization": "Bearer sk_test"}
    assert seen["timeout"] == z.TIMEOUT_SECONDS


# --- failures, each named -----------------------------------------------------------------

def test_without_a_key_nothing_is_sent(fake, monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "")
    with pytest.raises(z.InsightsError) as err:
        z.post("p1")
    assert err.value.kind == "not_configured"
    assert fake.calls == []


@pytest.mark.parametrize("status, kind", [
    (202, "pending"), (401, "unauthorized"), (403, "unauthorized"), (402, "not_included"),
    (429, "rate_limited"), (424, "failed"), (500, "unavailable"), (503, "unavailable"),
    (404, "bad_reply"), (400, "bad_reply"),
])
def test_each_status_becomes_a_named_kind(monkeypatch, status, kind):
    monkeypatch.setattr(z, "_send", FakeZernio(status=status, body={"error": "x"}))
    with pytest.raises(z.InsightsError) as err:
        z.post("p1")
    assert err.value.kind == kind


@pytest.mark.parametrize("failure", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
def test_unreachable_or_slow_is_unavailable(monkeypatch, failure):
    monkeypatch.setattr(z, "_send", FakeZernio(fail=failure))
    with pytest.raises(z.InsightsError) as err:
        z.post("p1")
    assert err.value.kind == "unavailable"


@pytest.mark.parametrize("fake_reply", [FakeZernio(text="<html>oops</html>"), FakeZernio(body=[1, 2])])
def test_an_unreadable_answer_is_a_bad_reply(monkeypatch, fake_reply):
    monkeypatch.setattr(z, "_send", fake_reply)
    with pytest.raises(z.InsightsError) as err:
        z.post("p1")
    assert err.value.kind == "bad_reply"


def test_the_key_never_reaches_the_logs(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_live_SECRET123")
    monkeypatch.setattr(z, "_send", FakeZernio(status=500, body={"msg": "boom"}))
    with pytest.raises(z.InsightsError):
        z.post("p1")
    assert caplog.records, "the failure should be logged"
    assert "SECRET123" not in caplog.text
