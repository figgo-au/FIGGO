"""Real-database tests (prototype milestone M2b): one business can't reach another's data,
proven against a real Postgres, real Supabase sign-in and real file storage.

They run ONLY in a separate, disposable Supabase project, never the development project
(shared by the team) or the live one:

    cd backend && .venv/Scripts/python -m pytest -m db

backend/.env.test (ignored by git, like .env) holds that project's settings:

    FIGGO_DISPOSABLE_TEST_PROJECT=yes
    SUPABASE_URL=https://<test-project>.supabase.co
    SUPABASE_ANON_KEY=...
    SUPABASE_SERVICE_ROLE_KEY=...        (to make and delete the test users)
    DATABASE_URL=postgresql://postgres.<test-project>:...@...pooler.supabase.com:5432/postgres

The tests refuse to run unless the file says it is a disposable test project, and unless it
names a different project from backend/.env. Each run makes two test users
(figgo-db-test-...@example.com) with a business each, a product, a photo and a linked
account, and deletes all of it at the end. Zernio and Claude stay fakes: nothing is linked
or written for real.
"""

from __future__ import annotations

import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from guard import load_test_settings
from PIL import Image

import app as app_module
import config
import db
import enhance
import storage
import zernio

BACKEND = Path(__file__).resolve().parents[2]


def _refuse(*args, **kwargs):
    raise AssertionError("a real-database test tried to call Zernio or Claude for real")


def use_test_project(mp: pytest.MonkeyPatch, settings: dict) -> None:
    """Point every setting at the test project, and keep Zernio and Claude fakes."""
    mp.setattr(config, "SUPABASE_URL", settings["SUPABASE_URL"].rstrip("/"))
    mp.setattr(config, "SUPABASE_ANON_KEY", settings["SUPABASE_ANON_KEY"])
    mp.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", settings["SUPABASE_SERVICE_ROLE_KEY"])
    mp.setattr(config, "DATABASE_URL", settings["DATABASE_URL"])
    mp.setattr(config, "APP_URL", "http://localhost:5173")
    mp.setattr(config, "ZERNIO_API_KEY", "sk_test")
    mp.setattr(config, "ANTHROPIC_API_KEY", "test-anthropic-key")
    mp.setattr(zernio, "_send", _refuse)
    mp.setattr(enhance, "_send", _refuse)


# --- These replace the top-level "no real service" fixtures for this folder only -----------
# (Same names, so pytest uses these here.) Zernio and Claude keep the top-level refusals.

@pytest.fixture(scope="session")
def settings() -> dict:
    return load_test_settings(BACKEND / ".env.test", BACKEND / ".env")


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch, settings):
    use_test_project(monkeypatch, settings)


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch, settings):
    use_test_project(monkeypatch, settings)


@pytest.fixture(autouse=True)
def no_real_storage(monkeypatch, settings):
    use_test_project(monkeypatch, settings)


# --- Supabase's admin API: the test users ----------------------------------------------

def _admin(settings: dict) -> httpx.Client:
    key = settings["SUPABASE_SERVICE_ROLE_KEY"]
    return httpx.Client(base_url=settings["SUPABASE_URL"].rstrip("/") + "/auth/v1",
                        headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=30)


def make_user(settings: dict, label: str) -> dict:
    email = f"figgo-db-test-{label}-{uuid.uuid4().hex[:10]}@example.com"
    password = f"Pw-{uuid.uuid4().hex}"
    with _admin(settings) as admin:
        r = admin.post("/admin/users", json={"email": email, "password": password, "email_confirm": True,
                                             "user_metadata": {"full_name": f"DB test {label}"}})
    assert r.status_code in (200, 201), f"couldn't make a test user: {r.status_code} {r.text[:200]}"
    return {"id": r.json()["id"], "email": email, "password": password}


def delete_user(settings: dict, user_id: str) -> None:
    with _admin(settings) as admin:
        admin.delete(f"/admin/users/{user_id}")


def a_photo() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (180, 90, 60)).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture
def photo_bytes() -> bytes:
    return a_photo()


def check_database_once(settings: dict) -> None:
    """One connection attempt before anything else. The pool retries for 30 seconds, and
    after a few refused passwords Supabase blocks new connections for a while
    (ECIRCUITBREAKER), so a wrong DATABASE_URL must stop the run at the first refusal."""
    import psycopg
    try:
        with psycopg.connect(settings["DATABASE_URL"], connect_timeout=10, prepare_threshold=None) as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError as exc:
        reason = str(exc).splitlines()[0]
        password = re.search(r"://[^:]+:(.*)@", settings["DATABASE_URL"])
        if password:
            reason = reason.replace(password.group(1), "<password>")
        pytest.fail("The test project's database refused the connection, so nothing was run. "
                    "Check DATABASE_URL in backend/.env.test (the Session pooler string, port 5432, "
                    "with the database password; a % in the password must be written %25). "
                    f"The database said: {reason[:300]}", pytrace=False)


# --- The world the tests look at ---------------------------------------------------------

@dataclass
class Business:
    user: dict
    client: TestClient
    id: str
    product_id: str | None = None
    photo_id: str | None = None


@dataclass
class World:
    a: Business
    b: Business
    settings: dict


def _logged_in_business(settings: dict, label: str, name: str) -> Business:
    user = make_user(settings, label)
    client = TestClient(app_module.app)
    r = client.post("/api/auth/login", json={"email": user["email"], "password": user["password"]})
    assert r.status_code == 200, f"test user {label} couldn't log in: {r.status_code} {r.text[:200]}"
    r = client.post("/api/business", json={"name": name, "category": "cafes_restaurants"})
    assert r.status_code == 201, f"test user {label} couldn't set up a business: {r.status_code} {r.text[:200]}"
    return Business(user=user, client=client, id=r.json()["id"])


@pytest.fixture(scope="session")
def world(settings):
    """Two logged-in test users, a business each, and for A: a product, a photo and a linked
    Instagram account (written straight into the table, as if linking had finished). Made
    once per run in the test project, and deleted at the end."""
    made: list[Business] = []
    check_database_once(settings)
    with pytest.MonkeyPatch.context() as mp:
        use_test_project(mp, settings)
        db.close()                                   # never reuse a pool made with other settings
        db.migrate()
        storage.ensure_bucket()
        try:
            a = _logged_in_business(settings, "a", "DB test business A")
            made.append(a)
            b = _logged_in_business(settings, "b", "DB test business B")
            made.append(b)
            r = a.client.post("/api/products", json={"name": "Flat white", "category": "Coffee",
                                                     "price_text": "$5"})
            assert r.status_code == 201, r.text
            a.product_id = r.json()["id"]
            r = a.client.post(f"/api/products/{a.product_id}/photos", content=a_photo(),
                              headers={"Content-Type": "image/png"})
            assert r.status_code == 201, r.text
            a.photo_id = r.json()["id"]
            with db.connection() as conn:
                conn.execute("INSERT INTO figgo.channel_connections (business_id, platform, status,"
                             " zernio_profile_id, zernio_account_id, handle)"
                             " VALUES (%s, 'instagram', 'connected', 'test-profile', 'test-account', 'a_test_cafe')",
                             (a.id,))
        except BaseException:
            _clean_up(settings, made)
            raise
    yield World(a=a, b=b, settings=settings)
    with pytest.MonkeyPatch.context() as mp:
        use_test_project(mp, settings)
        _clean_up(settings, made)


def _clean_up(settings: dict, made: list[Business]) -> None:
    """Delete what this run made: photo files, then the businesses (their products, photos
    and links go with them), then the test users."""
    ids = [b.id for b in made]
    try:
        if ids:
            with db.connection() as conn:
                paths = [r["storage_path"] for r in conn.execute(
                    "SELECT storage_path FROM figgo.product_photos WHERE business_id = ANY(%s::uuid[])", (ids,))]
            for path in paths:
                storage.remove(path)
            with db.connection() as conn:
                conn.execute("DELETE FROM figgo.businesses WHERE id = ANY(%s::uuid[])", (ids,))
    finally:
        for business in made:
            delete_user(settings, business.user["id"])
        db.close()
