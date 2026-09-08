"""Store behaviour — contacts, calls, and the seeding rules.

These run against `MemoryStore`, which shares its semantics with `PgStore`, so what holds
here is what should hold against Postgres. The one thing only a real database can prove is
that data outlives the process; that is verified by hand once DATABASE_URL is set.

Tasks: Backend-1 (KAN-4) - Backend-2 (KAN-5) - Backend-4 (KAN-7) - Backend-5 (KAN-6)
"""

import pytest

from crm import db, store


@pytest.fixture
def empty_store():
    """A clean MemoryStore for each test, restored afterwards."""
    previous = store.get_backend()
    store.set_backend(store.MemoryStore())
    yield store
    store.set_backend(previous)


# --- Backend selection --------------------------------------------------------


def test_no_database_url_means_in_memory(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    store.reset_backend()
    try:
        assert isinstance(store.get_backend(), store.MemoryStore)
        assert db.is_enabled() is False
    finally:
        store.reset_backend()


def test_connect_without_a_database_url_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        db.connect()


# --- Contacts (KAN-5) ---------------------------------------------------------


def test_new_contact_has_the_full_shape(empty_store):
    contact = empty_store.upsert_contact("Priya Raman", "0412 884 201")

    assert contact["name"] == "Priya Raman"
    assert contact["phone"] == "0412 884 201"
    assert contact["email"] is None
    assert contact["agency_id"] is None
    assert contact["first_seen"] == contact["last_seen"]


def test_an_anonymous_caller_is_not_a_contact(empty_store):
    assert empty_store.upsert_contact(None, None) is None


def test_same_phone_is_the_same_person(empty_store):
    first = empty_store.upsert_contact("Tom", "0438 119 070")
    second = empty_store.upsert_contact("Tom Whitfield", "0438 119 070")

    assert first["id"] == second["id"]
    assert len(empty_store.all_contacts()) == 1


def test_name_match_ignores_case(empty_store):
    first = empty_store.upsert_contact("Angela Costa", None)
    second = empty_store.upsert_contact("angela costa", "0401 552 318")

    assert first["id"] == second["id"]


def test_late_detail_fills_a_gap_but_never_overwrites(empty_store):
    empty_store.upsert_contact(None, "0427 610 885")
    filled = empty_store.upsert_contact("Dev Sharma", "0427 610 885")
    assert filled["name"] == "Dev Sharma"

    # A different name on a later call must not rewrite the one we already trust.
    later = empty_store.upsert_contact("D. Sharma", "0427 610 885")
    assert later["name"] == "Dev Sharma"


def test_email_is_captured_when_offered(empty_store):
    contact = empty_store.upsert_contact("Hannah Boyd", "0490 227 651", "hannah@example.com")
    assert contact["email"] == "hannah@example.com"


def test_last_seen_moves_on_a_repeat_call_but_first_seen_does_not(empty_store):
    first = empty_store.upsert_contact("Priya Raman", "0412 884 201")
    original_first_seen = first["first_seen"]

    again = empty_store.upsert_contact("Priya Raman", "0412 884 201")

    assert again["first_seen"] == original_first_seen
    assert again["last_seen"] >= original_first_seen


# --- Calls (KAN-7 / KAN-6) ----------------------------------------------------


def test_a_call_records_who_rang_and_what_came_up(empty_store):
    contact = empty_store.upsert_contact("Priya Raman", "0412 884 201")
    record = empty_store.record_call(
        call_id="c1", contact_id=contact["id"], listing_ids=["cameron-st"],
        classification="highly_probable", summary="Asked about the open home",
    )

    assert record["contact_id"] == contact["id"]
    assert record["listing_ids"] == ["cameron-st"]
    assert record["direction"] == "incoming"


def test_the_end_of_call_report_is_persisted_with_the_call(empty_store):
    report = {"reason_for_call": "Open home", "classification": "highly_probable",
              "key_details": ["Pre-approved"], "guardrail_flags": []}
    record = empty_store.record_call(
        call_id="c2", contact_id=None, listing_ids=[], classification="highly_probable",
        summary="Open home", report=report,
    )

    stored = next(c for c in empty_store.all_calls() if c["id"] == record["id"])
    assert stored["report"]["key_details"] == ["Pre-approved"]


def test_a_call_can_cover_several_listings(empty_store):
    empty_store.record_call(
        call_id="c3", contact_id=None, listing_ids=["nicholson-st", "darling-st"],
        classification="needs_follow_up", summary="Comparing both rentals",
    )

    assert len(empty_store.calls_for_listing("nicholson-st")) == 1
    assert len(empty_store.calls_for_listing("darling-st")) == 1
    assert empty_store.calls_for_listing("wharf-rd") == []


def test_a_listing_timeline_reads_newest_first(empty_store):
    empty_store.record_call(call_id="old", contact_id=None, listing_ids=["cameron-st"],
                            classification="rejected", summary="older",
                            at="2026-09-01T10:00:00+00:00")
    empty_store.record_call(call_id="new", contact_id=None, listing_ids=["cameron-st"],
                            classification="highly_probable", summary="newer",
                            at="2026-09-05T10:00:00+00:00")

    timeline = empty_store.calls_for_listing("cameron-st")
    assert [c["summary"] for c in timeline] == ["newer", "older"]


def test_hydrate_inlines_the_contact_for_the_ui(empty_store):
    contact = empty_store.upsert_contact("Tom Whitfield", "0438 119 070")
    record = empty_store.record_call(
        call_id="c4", contact_id=contact["id"], listing_ids=["cameron-st"],
        classification="needs_follow_up", summary="Wants the strata report",
    )

    assert empty_store.hydrate(record)["contact"]["name"] == "Tom Whitfield"


def test_an_anonymous_call_hydrates_without_a_contact(empty_store):
    record = empty_store.record_call(
        call_id="c5", contact_id=None, listing_ids=[], classification="unclassified",
        summary="Hung up",
    )
    assert empty_store.hydrate(record)["contact"] is None


def test_call_stats_counts_calls_and_hot_leads_per_listing(empty_store):
    empty_store.record_call(call_id="a", contact_id=None, listing_ids=["cameron-st"],
                            classification="highly_probable", summary="hot")
    empty_store.record_call(call_id="b", contact_id=None, listing_ids=["cameron-st"],
                            classification="rejected", summary="cold")
    empty_store.record_call(call_id="c", contact_id=None,
                            listing_ids=["cameron-st", "wharf-rd"],
                            classification="highly_probable", summary="both")

    stats = empty_store.call_stats_by_listing()

    assert stats["cameron-st"] == {"call_count": 3, "hot_count": 2}
    assert stats["wharf-rd"] == {"call_count": 1, "hot_count": 1}


def test_call_stats_omits_listings_with_no_calls(empty_store):
    """Callers fill the gap themselves -- the query only returns listings that have calls."""
    empty_store.record_call(call_id="a", contact_id=None, listing_ids=["cameron-st"],
                            classification="rejected", summary="only one")

    stats = empty_store.call_stats_by_listing()

    assert "beattie-st" not in stats
    assert stats["cameron-st"]["hot_count"] == 0


def test_hydrated_timeline_inlines_each_caller(empty_store):
    a = empty_store.upsert_contact("Priya Raman", "+61412884201")
    b = empty_store.upsert_contact("Tom Whitfield", "+61438119070")
    empty_store.record_call(call_id="1", contact_id=a["id"], listing_ids=["cameron-st"],
                            classification="highly_probable", summary="first")
    empty_store.record_call(call_id="2", contact_id=b["id"], listing_ids=["cameron-st"],
                            classification="needs_follow_up", summary="second")

    timeline = empty_store.hydrated_calls_for_listing("cameron-st")

    assert {c["contact"]["name"] for c in timeline} == {"Priya Raman", "Tom Whitfield"}


def test_hydrated_timeline_handles_an_anonymous_caller(empty_store):
    """The LEFT JOIN returns all-NULL contact columns here -- it must not build a ghost."""
    empty_store.record_call(call_id="anon", contact_id=None, listing_ids=["cameron-st"],
                            classification="unclassified", summary="never gave a name")

    timeline = empty_store.hydrated_calls_for_listing("cameron-st")

    assert len(timeline) == 1
    assert timeline[0]["contact"] is None


def test_hydrated_timeline_matches_hydrating_one_at_a_time(empty_store):
    """The fast path must return exactly what the per-record path returned."""
    empty_store.reset()

    fast = empty_store.hydrated_calls_for_listing("cameron-st")
    slow = [empty_store.hydrate(c) for c in empty_store.calls_for_listing("cameron-st")]

    assert [c["id"] for c in fast] == [c["id"] for c in slow]
    assert [(c["contact"] or {}).get("name") for c in fast] == \
           [(c["contact"] or {}).get("name") for c in slow]


def test_hydrated_timeline_is_empty_for_a_listing_with_no_calls(empty_store):
    assert empty_store.hydrated_calls_for_listing("nothing-here") == []


def test_call_stats_agrees_with_calls_for_listing(empty_store):
    """The fast path and the slow path must not drift apart."""
    empty_store.reset()

    stats = empty_store.call_stats_by_listing()

    for listing_id, row in stats.items():
        assert row["call_count"] == len(empty_store.calls_for_listing(listing_id))


# --- Seeding safety (KAN-4) ---------------------------------------------------


def test_reset_gives_an_identical_starting_state(empty_store):
    empty_store.reset()
    contacts, calls = len(empty_store.all_contacts()), len(empty_store.all_calls())

    empty_store.reset()

    assert len(empty_store.all_contacts()) == contacts
    assert len(empty_store.all_calls()) == calls


def test_reset_without_seeding_leaves_it_empty(empty_store):
    empty_store.reset(seed=False)
    assert empty_store.all_contacts() == []
    assert empty_store.all_calls() == []


def test_init_never_reseeds_a_store_that_already_has_data(empty_store):
    """The safety property behind KAN-4.

    `init()` runs on every import. Against Postgres that means every server restart, so
    if it reseeded unconditionally it would destroy real customer data each time the
    process came up.
    """
    empty_store.upsert_contact("Real Customer", "0400 000 000")

    empty_store.init()

    names = [c["name"] for c in empty_store.all_contacts()]
    assert names == ["Real Customer"]


def test_init_seeds_an_empty_store(empty_store):
    assert empty_store.get_backend().is_empty()

    empty_store.init()

    assert len(empty_store.all_contacts()) == 6
    assert len(empty_store.all_calls()) == 10


def test_init_does_not_touch_postgres_at_all(empty_store):
    """`init()` runs on import, so it must never reach the database.

    Seeding Postgres from here would put a network round-trip in front of every import
    -- including every test run -- for a database that only needs seeding once, at setup.
    """
    calls = []

    class RecordingBackend:
        def is_empty(self):
            calls.append("is_empty")
            return True

    empty_store.set_backend(RecordingBackend())
    empty_store.init()

    assert calls == [], "init() queried a non-memory backend"
