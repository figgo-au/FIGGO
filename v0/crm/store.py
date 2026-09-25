"""Contacts and the calls filed against each listing.

Two interchangeable backends behind one module-level API:

    PgStore      Postgres. Activates when DATABASE_URL is set. Survives restarts.
    MemoryStore  Process-local dicts. Used when there is no DATABASE_URL.

Same split, and the same reasoning, as `crm/vectors.py`: a fresh clone with no database
still runs, and the test suite needs no Postgres. Every public function below keeps the
signature it had when the store was memory-only, so `demo.py` and the agent modules did
not have to change when Postgres arrived.

The backend is chosen on first *use*, never at import. `demo.py` imports this module
before it calls `load_dotenv()`, so at import time DATABASE_URL does not exist yet --
deciding early meant every request quietly hit an in-memory store while a perfectly good
database sat idle, and the app looked like it worked because the seed data matched.

Seeding follows the same logic. The in-memory store is seeded the moment it is created,
because a demo that opens with an empty Listings tab looks broken. Postgres is never
seeded automatically: it persists, so it needs seeding exactly once at setup, and wiping
a real database on every server start would be a catastrophe rather than a convenience.
`reset()`, behind `POST /api/reset`, is the deliberate way back to a clean demo state.

Tasks: Backend-1 (KAN-4) - Backend-2 (KAN-5) - Backend-4 (KAN-7) - Backend-5 (KAN-6)
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from contracts import CallRecord, Contact

from . import db

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ago(**kwargs) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _merge_contact(existing: Contact, name: str | None, phone: str | None,
                   email: str | None) -> Contact:
    """Late-arriving detail fills a gap, but never overwrites what we already have.

    A caller who gives their name on the second call should gain a name; one who gives a
    different spelling on the third should not silently rewrite the first.
    """
    if name and not existing["name"]:
        existing["name"] = name
    if phone and not existing["phone"]:
        existing["phone"] = phone
    if email and not existing.get("email"):
        existing["email"] = email
    return existing


# --- In-memory ----------------------------------------------------------------


class MemoryStore:
    """Dict-backed. Everything is lost on restart, which is the whole reason KAN-4 exists."""

    def __init__(self) -> None:
        self._contacts: dict[str, Contact] = {}
        self._calls: dict[str, CallRecord] = {}

    def upsert_contact(self, name, phone, email=None):
        if not name and not phone and not email:
            return None

        existing = None
        if phone:
            existing = next((c for c in self._contacts.values() if c["phone"] == phone), None)
        if existing is None and name:
            existing = next(
                (c for c in self._contacts.values()
                 if c["name"] and c["name"].lower() == name.lower()),
                None,
            )

        if existing:
            _merge_contact(existing, name, phone, email)
            existing["last_seen"] = _now()
            return existing

        now = _now()
        contact = Contact(id=_new_id("ct"), name=name, phone=phone, email=email,
                          first_seen=now, last_seen=now, agency_id=None)
        self._contacts[contact["id"]] = contact
        return contact

    def all_contacts(self):
        return sorted(self._contacts.values(), key=lambda c: c["first_seen"], reverse=True)

    def get_contact(self, contact_id):
        return self._contacts.get(contact_id)

    def record_call(self, *, call_id, contact_id, listing_ids, classification, summary,
                    report=None, direction="incoming", at=None):
        record = CallRecord(
            id=_new_id("cl"), call_id=call_id, contact_id=contact_id,
            listing_ids=list(listing_ids), direction=direction, at=at or _now(),
            classification=classification, summary=summary, report=report,
        )
        self._calls[record["id"]] = record
        return record

    def all_calls(self):
        return sorted(self._calls.values(), key=lambda c: c["at"], reverse=True)

    def calls_for_listing(self, listing_id):
        return [c for c in self.all_calls() if listing_id in c["listing_ids"]]

    def call_stats_by_listing(self):
        stats: dict[str, dict[str, int]] = {}
        for call in self._calls.values():
            for listing_id in call["listing_ids"]:
                row = stats.setdefault(listing_id, {"call_count": 0, "hot_count": 0})
                row["call_count"] += 1
                if call["classification"] == "highly_probable":
                    row["hot_count"] += 1
        return stats

    def hydrated_calls_for_listing(self, listing_id):
        return [
            {**call, "contact": self.get_contact(call["contact_id"]) if call["contact_id"] else None}
            for call in self.calls_for_listing(listing_id)
        ]

    def clear(self):
        self._contacts.clear()
        self._calls.clear()

    def is_empty(self):
        return not self._contacts and not self._calls


# --- Postgres -----------------------------------------------------------------


class PgStore:
    """Postgres-backed. Schema lives in `crm/migrations/002_core_tables.sql`.

    Timestamps cross the boundary as UTC ISO-8601 strings per EPIC.md 4.4 and are stored
    as `timestamptz`; the end-of-call report is stored as `jsonb`.
    """

    _CONTACT_COLS = "id, name, phone, email, first_seen, last_seen, agency_id"
    _CALL_COLS = ("id, call_id, contact_id, listing_ids, direction, at,"
                  " classification, summary, report")

    def __init__(self) -> None:
        applied = db.apply_migrations()
        if applied:
            log.info("applied migrations: %s", ", ".join(applied))

    @staticmethod
    def _iso(value) -> str:
        return value.isoformat() if isinstance(value, datetime) else str(value)

    def _contact_row(self, row) -> Contact:
        return Contact(
            id=row[0], name=row[1], phone=row[2], email=row[3],
            first_seen=self._iso(row[4]), last_seen=self._iso(row[5]), agency_id=row[6],
        )

    def _call_row(self, row) -> CallRecord:
        return CallRecord(
            id=row[0], call_id=row[1], contact_id=row[2], listing_ids=list(row[3] or []),
            direction=row[4], at=self._iso(row[5]), classification=row[6],
            summary=row[7], report=row[8],
        )

    def upsert_contact(self, name, phone, email=None):
        if not name and not phone and not email:
            return None

        with db.connect() as conn, conn.cursor() as cur:
            found = None
            if phone:
                cur.execute(
                    f"SELECT {self._CONTACT_COLS} FROM contacts WHERE phone = %s LIMIT 1",
                    (phone,),
                )
                found = cur.fetchone()
            if found is None and name:
                cur.execute(
                    f"SELECT {self._CONTACT_COLS} FROM contacts"
                    " WHERE lower(name) = lower(%s) LIMIT 1",
                    (name,),
                )
                found = cur.fetchone()

            if found:
                merged = _merge_contact(self._contact_row(found), name, phone, email)
                cur.execute(
                    "UPDATE contacts SET name = %s, phone = %s, email = %s,"
                    " last_seen = now() WHERE id = %s"
                    f" RETURNING {self._CONTACT_COLS}",
                    (merged["name"], merged["phone"], merged["email"], merged["id"]),
                )
            else:
                cur.execute(
                    "INSERT INTO contacts (id, name, phone, email)"
                    " VALUES (%s, %s, %s, %s)"
                    f" RETURNING {self._CONTACT_COLS}",
                    (_new_id("ct"), name, phone, email),
                )
            row = cur.fetchone()
            conn.commit()
            return self._contact_row(row)

    def all_contacts(self):
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._CONTACT_COLS} FROM contacts ORDER BY first_seen DESC"
            )
            return [self._contact_row(r) for r in cur.fetchall()]

    def get_contact(self, contact_id):
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._CONTACT_COLS} FROM contacts WHERE id = %s", (contact_id,)
            )
            row = cur.fetchone()
            return self._contact_row(row) if row else None

    def record_call(self, *, call_id, contact_id, listing_ids, classification, summary,
                    report=None, direction="incoming", at=None):
        from psycopg.types.json import Jsonb

        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO calls (id, call_id, contact_id, listing_ids, direction,"
                " at, classification, summary, report)"
                " VALUES (%s, %s, %s, %s, %s, %s::timestamptz, %s, %s, %s)"
                f" RETURNING {self._CALL_COLS}",
                (_new_id("cl"), call_id, contact_id, list(listing_ids), direction,
                 at or _now(), classification, summary,
                 Jsonb(report) if report is not None else None),
            )
            row = cur.fetchone()
            conn.commit()
            return self._call_row(row)

    def all_calls(self):
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {self._CALL_COLS} FROM calls ORDER BY at DESC")
            return [self._call_row(r) for r in cur.fetchall()]

    def calls_for_listing(self, listing_id):
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._CALL_COLS} FROM calls"
                " WHERE listing_ids @> ARRAY[%s]::text[] ORDER BY at DESC",
                (listing_id,),
            )
            return [self._call_row(r) for r in cur.fetchall()]

    def call_stats_by_listing(self):
        """Counts for every listing in one query, rather than one query per listing.

        The listings page needs a call count and a hot-lead count per property. Asking
        per listing meant 26 round trips and a 6-second page; a single grouped query is
        one round trip regardless of how big the book grows.
        """
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT listing_id, count(*) AS call_count,"
                " count(*) FILTER (WHERE classification = 'highly_probable') AS hot_count"
                " FROM calls, unnest(listing_ids) AS listing_id"
                " GROUP BY listing_id"
            )
            return {
                row[0]: {"call_count": int(row[1]), "hot_count": int(row[2])}
                for row in cur.fetchall()
            }

    def hydrated_calls_for_listing(self, listing_id):
        """A listing's timeline with each caller already inlined -- one query, not N+1.

        Fetching the calls and then a contact per call meant a round trip per row. On a
        connection with real latency that is the difference between a page that opens and
        one that visibly loads.
        """
        call_cols = ", ".join(f"c.{c.strip()}" for c in self._CALL_COLS.split(","))
        contact_cols = ", ".join(f"ct.{c.strip()}" for c in self._CONTACT_COLS.split(","))
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {call_cols}, {contact_cols}"
                " FROM calls c LEFT JOIN contacts ct ON ct.id = c.contact_id"
                " WHERE c.listing_ids @> ARRAY[%s]::text[]"
                " ORDER BY c.at DESC",
                (listing_id,),
            )
            split = len(self._CALL_COLS.split(","))
            rows = []
            for row in cur.fetchall():
                call = self._call_row(row[:split])
                # LEFT JOIN gives all-NULL contact columns when the caller was anonymous.
                contact = self._contact_row(row[split:]) if row[split] is not None else None
                rows.append({**call, "contact": contact})
            return rows

    def clear(self):
        # Explicit transaction: connections are autocommit, and a half-cleared database
        # -- contacts gone, their calls still pointing at nothing -- is worse than either
        # outcome on its own.
        with db.connect() as conn, conn.transaction():
            with conn.cursor() as cur:
                # calls first -- it references contacts.
                cur.execute("DELETE FROM calls")
                cur.execute("DELETE FROM contacts")

    def is_empty(self):
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contacts")
            no_contacts = int(cur.fetchone()[0]) == 0
            cur.execute("SELECT count(*) FROM calls")
            return no_contacts and int(cur.fetchone()[0]) == 0


# --- Backend selection --------------------------------------------------------

_backend = None


def get_backend():
    """The active store. Postgres when DATABASE_URL is set, otherwise in-memory.

    Chosen on first *use*, never at import. That matters: `demo.py` imports this module
    before it calls `load_dotenv()`, so at import time DATABASE_URL does not exist yet.
    Deciding here rather than at import means the app reads the environment only once it
    is actually populated -- otherwise every request silently hit an in-memory store
    while a perfectly good database sat idle.
    """
    global _backend
    if _backend is None:
        if db.is_enabled():
            log.info("store: postgres")
            _backend = PgStore()
        else:
            log.info("store: in-memory (no DATABASE_URL)")
            _backend = MemoryStore()
            # Assign first, then seed: _seed() calls back through this function.
            _seed()
    return _backend


def set_backend(backend) -> None:
    """Override the active backend. Used by tests."""
    global _backend
    _backend = backend


def reset_backend() -> None:
    """Forget the cached backend so the next call re-reads the environment."""
    global _backend
    _backend = None


# --- Public API ---------------------------------------------------------------
# Thin delegations. Signatures are unchanged from the memory-only version, which is why
# `demo.py` and the agent modules needed no edits when Postgres landed.


def upsert_contact(name: str | None, phone: str | None,
                   email: str | None = None) -> Contact | None:
    """File the caller.

    Matching is on phone first (the stable identifier), then an exact, case-insensitive
    name match. Returns None when the call yielded nothing identifying at all: an
    anonymous caller who never gave a name or number isn't a contact, just a call.
    """
    return get_backend().upsert_contact(name, phone, email)


def all_contacts() -> list[Contact]:
    return get_backend().all_contacts()


def get_contact(contact_id: str) -> Contact | None:
    return get_backend().get_contact(contact_id)


def record_call(*, call_id: str, contact_id: str | None, listing_ids: list[str],
                classification: str, summary: str, report: dict | None = None,
                direction: str = "incoming", at: str | None = None) -> CallRecord:
    return get_backend().record_call(
        call_id=call_id, contact_id=contact_id, listing_ids=listing_ids,
        classification=classification, summary=summary, report=report,
        direction=direction, at=at,
    )


def all_calls() -> list[CallRecord]:
    return get_backend().all_calls()


def calls_for_listing(listing_id: str) -> list[CallRecord]:
    return get_backend().calls_for_listing(listing_id)


def call_stats_by_listing() -> dict[str, dict[str, int]]:
    """`{listing_id: {"call_count": n, "hot_count": n}}` for every listing with calls.

    One query for the whole book. Use this instead of calling `calls_for_listing()` in a
    loop: the listing book is not fixed at six any more and grows as agencies add their
    own, so a per-listing query turns the listings page into a stopwatch.
    """
    return get_backend().call_stats_by_listing()


def hydrate(record: CallRecord) -> dict:
    """A call record with its contact inlined, for the UI.

    Fine for a single record. For a whole timeline use `hydrated_calls_for_listing()`,
    which does the same job in one query instead of one per call.
    """
    contact = get_contact(record["contact_id"]) if record["contact_id"] else None
    return {**record, "contact": contact}


def hydrated_calls_for_listing(listing_id: str) -> list[dict]:
    """A listing's timeline, newest first, with each caller inlined. One query."""
    return get_backend().hydrated_calls_for_listing(listing_id)


# --- Seed ---------------------------------------------------------------------


def reset(seed: bool = True) -> None:
    """Wipe and reseed. The deliberate path, behind `/api/reset`."""
    backend = get_backend()
    backend.clear()
    if seed:
        _seed()


def init() -> None:
    """Seed an empty in-memory store. Deliberately never touches Postgres.

    The in-memory store is seeded automatically by `get_backend()`, so this is only
    needed by tests that install a backend by hand. Postgres is left alone because it
    persists -- it needs seeding exactly once, at setup, via `reset()` or
    `POST /api/reset`, not on every process start.
    """
    try:
        backend = get_backend()
        if isinstance(backend, MemoryStore) and backend.is_empty():
            _seed()
    except Exception as exc:
        log.error("store init skipped: %s", exc)


def _seed() -> None:
    """Plausible history so every listing has a timeline before the first live call."""
    people = [
        ("Priya Raman", "0412 884 201"),
        ("Tom Whitfield", "0438 119 070"),
        ("Angela Costa", "0401 552 318"),
        ("Dev Sharma", "0455 903 744"),
        (None, "0427 610 885"),          # rang, never gave a name
        ("Hannah Boyd", "0490 227 651"),
    ]
    contacts = [upsert_contact(name, phone) for name, phone in people]

    seeded = [
        # (contact index, listing ids, direction, classification, summary, hours ago)
        (0, ["cameron-st"], "incoming", "highly_probable",
         "Asked about the Saturday open home, pre-approved and ready to buy", 5),
        (0, ["cameron-st"], "outgoing", "highly_probable",
         "Called back to confirm inspection time", 3),
        (1, ["cameron-st"], "incoming", "needs_follow_up",
         "Interested but wants to see the strata report first", 27),
        (2, ["beattie-st"], "incoming", "rejected",
         "Budget capped at $2.8m, well under the guide", 30),
        (3, ["beattie-st"], "incoming", "highly_probable",
         "Selling in Rozelle, wants an appraisal and to inspect", 52),
        (4, ["nicholson-st"], "incoming", "needs_follow_up",
         "Rental enquiry, asked about pets -- needs owner's answer", 8),
        (5, ["nicholson-st", "darling-st"], "incoming", "needs_follow_up",
         "Comparing both rentals, wants to inspect on the same evening", 20),
        (1, ["darling-st"], "outgoing", "rejected",
         "Followed up on the studio -- has since signed elsewhere", 74),
        (2, ["wharf-rd"], "incoming", "needs_follow_up",
         "Asked for the waterfront home's full contract of sale", 45),
        (3, ["evans-st"], "incoming", "rejected",
         "Wanted to inspect but it's already under offer", 60),
    ]

    for idx, listing_ids, direction, classification, summary, hours in seeded:
        contact = contacts[idx]
        record_call(
            call_id=f"seed_{uuid.uuid4().hex[:6]}",
            contact_id=contact["id"] if contact else None,
            listing_ids=listing_ids,
            classification=classification,
            summary=summary,
            direction=direction,
            at=_ago(hours=hours),
        )
