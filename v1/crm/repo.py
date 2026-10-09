"""CRM storage: one interface, two backends, and tenancy you cannot forget.

Every CRM table (contacts, conversations, bookings, calls, listings...) is reached through a
`Repo` bound to ONE business at construction -- the same rule as `pg_store.PgStore`. There
is no `business_id` argument on any method, so there is nothing to forget to pass, and no
way to widen a repo you already hold.

- `PgRepo` appends `AND business_id = %s` to every statement. On top of that, every CRM
  table has `UNIQUE (business_id, id)` and child rows reference parents through composite
  foreign keys `(business_id, parent_id)`, so even a forged id cannot link one tenant's row
  to another's: Postgres refuses it (verified on the shared database, PG 17).
- `JsonRepo` keeps one file per business under DATA_DIR/crm/. It is what runs with no
  database: the no-credentials test suite and the open-mode demo. The path is resolved on
  every call, so the tests' temporary DATA_DIR isolates it with no extra wiring.

The one legitimate cross-tenant reader (work lists for the background worker, and finding
which business a public link or webhook belongs to) is `Unscoped`, used only by
`crm/routing.py`. Two doors, and the unsafe one is obvious in a diff.

Filters are a dict of `column` or `column__op` -> value, where op is one of
eq, ne, in, lt, lte, gt, gte, isnull, contains (array holds the value). Column names are
always checked against the table spec before they reach SQL; values are always parameters.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterator

import config
import db
from core import clock


class Conflict(Exception):
    """A uniqueness rule was broken (a phone number already on another contact, say)."""


class Invalid(ValueError):
    """A reference points at something that doesn't exist in this business."""


@dataclass(frozen=True)
class Table:
    name: str
    prefix: str
    columns: tuple[str, ...]                 # every column except id and business_id
    json_cols: frozenset[str] = frozenset()
    array_cols: frozenset[str] = frozenset()
    time_cols: frozenset[str] = frozenset()
    numeric_cols: frozenset[str] = frozenset()
    defaults: dict[str, Any] = field(default_factory=dict)   # value, or a no-arg callable
    unique: tuple[tuple[str, ...], ...] = ()  # per business; Postgres has the real index
    order: str = "-created_at"

    def check(self, col: str) -> str:
        if col not in self.columns and col not in ("id", "business_id"):
            raise ValueError(f"{self.name} has no column {col!r}")
        return col


_ID_LOCK = threading.Lock()
_last_us = 0


def new_id(prefix: str) -> str:
    """Time-ordered ids (microseconds since the epoch, then randomness), so rows written in
    the same instant still sort in the order they were written -- a timeline of five
    activities stamped by one request reads in order, not shuffled."""
    global _last_us
    with _ID_LOCK:
        now_us = time.time_ns() // 1000
        _last_us = max(now_us, _last_us + 1)
        stamp = _last_us
    return f"{prefix}_{stamp:014x}{uuid.uuid4().hex[:6]}"


_OPS = {"eq", "ne", "in", "lt", "lte", "gt", "gte", "isnull", "contains"}


def _split(key: str) -> tuple[str, str]:
    col, _, op = key.partition("__")
    op = op or "eq"
    if op not in _OPS:
        raise ValueError(f"unknown filter operator {op!r}")
    return col, op


def _order(table: Table, order: str | None) -> tuple[str, bool]:
    spec = order or table.order
    desc = spec.startswith("-")
    return table.check(spec.lstrip("-")), desc


def _fill(table: Table, values: dict, *, business_id: str) -> dict:
    """A complete row: defaults for anything omitted, timestamps stamped from the clock."""
    unknown = set(values) - set(table.columns) - {"id"}
    if unknown:
        raise ValueError(f"{table.name} has no column(s) {sorted(unknown)}")
    now = clock.iso(clock.now_utc())
    row = {"id": values.get("id") or new_id(table.prefix), "business_id": business_id}
    for col in table.columns:
        if col in values:
            row[col] = values[col]
        elif col in table.defaults:
            d = table.defaults[col]
            row[col] = d() if callable(d) else (json.loads(json.dumps(d)) if isinstance(d, (dict, list)) else d)
        elif col in ("created_at", "updated_at"):
            row[col] = now
        else:
            row[col] = None
    return _normalise(table, row)


def _normalise(table: Table, row: dict) -> dict:
    """Times as UTC ISO strings, numbers as floats: the same shape from either backend."""
    for col in table.time_cols & row.keys():
        if row[col] is not None:
            row[col] = clock.iso(row[col])
    for col in table.numeric_cols & row.keys():
        if row[col] is not None:
            row[col] = float(row[col])
    for col in table.array_cols & row.keys():
        row[col] = list(row[col] or [])
    return row


# --- Postgres ------------------------------------------------------------------------------

def _pg_value(table: Table, col: str, value):
    from psycopg.types.json import Jsonb
    if value is None:
        return None
    if col in table.json_cols:
        return Jsonb(value)
    if col in table.time_cols:
        return clock.parse(value)
    if col in table.array_cols:
        return list(value)
    return value


def _pg_where(table: Table, where: dict | None, search: tuple[tuple[str, ...], str] | None,
              ) -> tuple[str, list]:
    parts: list[str] = []
    params: list = []
    for key, value in (where or {}).items():
        col, op = _split(key)
        table.check(col)
        if op == "isnull":
            parts.append(f"{col} IS {'' if value else 'NOT '}NULL")
        elif op == "in":
            values = list(value)
            if not values:
                parts.append("FALSE")
            else:
                parts.append(f"{col} = ANY(%s)")
                params.append([_pg_value(table, col, v) for v in values])
        elif op == "contains":
            parts.append(f"%s = ANY({col})")
            params.append(value)
        else:
            sym = {"eq": "=", "ne": "IS DISTINCT FROM", "lt": "<", "lte": "<=", "gt": ">", "gte": ">="}[op]
            parts.append(f"{col} {sym} %s")
            params.append(_pg_value(table, col, value))
    if search and search[1].strip():
        cols, text = search
        ors = []
        for c in cols:
            table.check(c)
            ors.append(f"{c}::text ILIKE %s")
            params.append(f"%{_like_escape(text.strip())}%")
        parts.append("(" + " OR ".join(ors) + ")")
    return "".join(f" AND {p}" for p in parts), params


def _like_escape(text: str) -> str:
    return re.sub(r"([\\%_])", r"\\\1", text)


def _pg_row(table: Table, row) -> dict:
    d = dict(zip(("id", "business_id") + table.columns, row))
    for col, value in d.items():
        if isinstance(value, Decimal):
            d[col] = float(value)
        elif isinstance(value, datetime):
            d[col] = clock.iso(value)
        elif isinstance(value, date):
            d[col] = value.isoformat()
    return _normalise(table, d)


def _translate(exc: Exception) -> Exception:
    import psycopg.errors as pe
    if isinstance(exc, pe.UniqueViolation):
        return Conflict(str(getattr(exc.diag, "constraint_name", "") or exc))
    if isinstance(exc, pe.ForeignKeyViolation):
        return Invalid("that refers to a record that doesn't exist in this business")
    return exc


class PgRepo:
    def __init__(self, business_id: str, conn=None) -> None:
        if not business_id:
            raise ValueError("a CRM repo must be bound to a business")
        self.business_id = business_id
        self._conn = conn

    @contextmanager
    def _cursor(self):
        if self._conn is not None:
            with self._conn.cursor() as cur:
                yield cur
        else:
            with db.connect() as conn, conn.cursor() as cur:
                yield cur

    def _run(self, sql: str, params: list, fetch: str = "none"):
        try:
            with self._cursor() as cur:
                cur.execute(sql, params)
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                return cur.rowcount
        except Exception as exc:
            raise _translate(exc) from exc

    @contextmanager
    def tx(self, lock: str | None = None) -> Iterator["PgRepo"]:
        """Everything inside lands together. `lock` serialises on a per-business key
        (booking a slot, say), so two requests can't both see the slot free."""
        if self._conn is not None:
            yield self
            return
        with db.connect() as conn, conn.transaction():
            if lock:
                with conn.cursor() as cur:
                    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"{self.business_id}:{lock}"])
            yield PgRepo(self.business_id, conn)

    def _select(self, table: Table) -> str:
        return f"SELECT id, business_id, {', '.join(table.columns)} FROM {table.name}"

    def insert(self, table: Table, values: dict) -> dict:
        row = _fill(table, values, business_id=self.business_id)
        cols = ("id", "business_id") + table.columns
        sql = (f"INSERT INTO {table.name} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
               f" RETURNING id, business_id, {', '.join(table.columns)}")
        got = self._run(sql, [_pg_value(table, c, row[c]) for c in cols], "one")
        return _pg_row(table, got)

    def get(self, table: Table, row_id: str) -> dict | None:
        got = self._run(f"{self._select(table)} WHERE id = %s AND business_id = %s",
                        [row_id, self.business_id], "one")
        return _pg_row(table, got) if got else None

    def update(self, table: Table, row_id: str, **fields) -> dict:
        for col in fields:
            if col in ("id", "business_id", "created_at"):
                raise ValueError(f"{col} cannot be changed")
            table.check(col)
        if "updated_at" in table.columns:
            fields["updated_at"] = clock.iso(clock.now_utc())
        if not fields:
            got = self.get(table, row_id)
            if got is None:
                raise KeyError(row_id)
            return got
        sets = ", ".join(f"{c} = %s" for c in fields)
        sql = (f"UPDATE {table.name} SET {sets} WHERE id = %s AND business_id = %s"
               f" RETURNING id, business_id, {', '.join(table.columns)}")
        got = self._run(sql, [_pg_value(table, c, v) for c, v in fields.items()]
                        + [row_id, self.business_id], "one")
        if got is None:
            raise KeyError(row_id)
        return _pg_row(table, got)

    def list(self, table: Table, where: dict | None = None, *, order: str | None = None,
             limit: int | None = None, offset: int = 0,
             search: tuple[tuple[str, ...], str] | None = None) -> list[dict]:
        clause, params = _pg_where(table, where, search)
        col, desc = _order(table, order)
        sql = (f"{self._select(table)} WHERE business_id = %s{clause}"
               f" ORDER BY {col} {'DESC' if desc else 'ASC'} NULLS LAST, id {'DESC' if desc else 'ASC'}")
        if limit is not None:
            sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
        rows = self._run(sql, [self.business_id] + params, "all")
        return [_pg_row(table, r) for r in rows]

    def count(self, table: Table, where: dict | None = None, *,
              search: tuple[tuple[str, ...], str] | None = None) -> int:
        clause, params = _pg_where(table, where, search)
        got = self._run(f"SELECT count(*) FROM {table.name} WHERE business_id = %s{clause}",
                        [self.business_id] + params, "one")
        return int(got[0])

    def delete(self, table: Table, row_id: str) -> bool:
        n = self._run(f"DELETE FROM {table.name} WHERE id = %s AND business_id = %s",
                      [row_id, self.business_id])
        return bool(n)

    def delete_where(self, table: Table, where: dict) -> int:
        if not where:
            raise ValueError("delete_where needs a filter")
        clause, params = _pg_where(table, where, None)
        return int(self._run(f"DELETE FROM {table.name} WHERE business_id = %s{clause}",
                             [self.business_id] + params))


# --- JSON file -----------------------------------------------------------------------------

_LOCK = threading.RLock()
_CACHE: dict[str, dict] = {}


def _safe(business_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", business_id)


def _json_dir() -> Path:
    return Path(config.DATA_DIR) / "crm"


def _load(path: Path) -> dict:
    key = str(path.resolve())
    data = _CACHE.get(key)
    if data is None:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        _CACHE[key] = data
    return data


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _cmp_value(table: Table, col: str, value):
    if value is None:
        return None
    if col in table.time_cols:
        return clock.parse(value)
    return value


def _validate(table: Table, where: dict | None, search) -> None:
    for key in where or {}:
        table.check(_split(key)[0])
    for col in (search[0] if search else ()):
        table.check(col)


def _matches(table: Table, row: dict, where: dict | None,
             search: tuple[tuple[str, ...], str] | None) -> bool:
    for key, value in (where or {}).items():
        col, op = _split(key)
        table.check(col)
        have = _cmp_value(table, col, row.get(col))
        if op == "isnull":
            if (have is None) != bool(value):
                return False
            continue
        if op == "in":
            if have not in {_cmp_value(table, col, v) for v in value}:
                return False
            continue
        if op == "contains":
            if value not in (row.get(col) or []):
                return False
            continue
        want = _cmp_value(table, col, value)
        if op == "eq" and have != want:
            return False
        if op == "ne" and have == want:
            return False
        if op in ("lt", "lte", "gt", "gte"):
            if have is None:
                return False
            if op == "lt" and not have < want:
                return False
            if op == "lte" and not have <= want:
                return False
            if op == "gt" and not have > want:
                return False
            if op == "gte" and not have >= want:
                return False
    if search and search[1].strip():
        text = search[1].strip().lower()
        if not any(text in str(row.get(table.check(c)) or "").lower() for c in search[0]):
            return False
    return True


def _sort(table: Table, rows: list[dict], order: str | None) -> list[dict]:
    col, desc = _order(table, order)
    rows = sorted(rows, key=lambda r: r["id"], reverse=desc)
    present = [r for r in rows if r.get(col) is not None]
    missing = [r for r in rows if r.get(col) is None]
    present.sort(key=lambda r: _cmp_value(table, col, r[col]), reverse=desc)
    return present + missing      # NULLS LAST either way, as the Postgres side asks for


class JsonRepo:
    def __init__(self, business_id: str) -> None:
        if not business_id:
            raise ValueError("a CRM repo must be bound to a business")
        self.business_id = business_id

    @property
    def path(self) -> Path:
        return _json_dir() / f"{_safe(self.business_id)}.json"

    def _rows(self, table: Table) -> dict[str, dict]:
        return _load(self.path).setdefault(table.name, {})

    @contextmanager
    def tx(self, lock: str | None = None) -> Iterator["JsonRepo"]:
        with _LOCK:
            yield self

    def _check_unique(self, table: Table, row: dict) -> None:
        for cols in table.unique:
            values = [row.get(c) for c in cols]
            if any(v is None for v in values):
                continue
            norm = [v.lower() if isinstance(v, str) else v for v in values]
            for other in self._rows(table).values():
                if other["id"] == row["id"]:
                    continue
                theirs = [other.get(c).lower() if isinstance(other.get(c), str) else other.get(c) for c in cols]
                if theirs == norm:
                    raise Conflict(f"{table.name}: {'/'.join(cols)} already used")

    def insert(self, table: Table, values: dict) -> dict:
        with _LOCK:
            row = _fill(table, values, business_id=self.business_id)
            rows = self._rows(table)
            if row["id"] in rows:
                raise Conflict(f"{table.name}: id {row['id']} exists")
            self._check_unique(table, row)
            rows[row["id"]] = row
            _save(self.path, _load(self.path))
            return dict(row)

    def get(self, table: Table, row_id: str) -> dict | None:
        with _LOCK:
            row = self._rows(table).get(row_id)
            return json.loads(json.dumps(row)) if row else None

    def update(self, table: Table, row_id: str, **fields) -> dict:
        with _LOCK:
            rows = self._rows(table)
            if row_id not in rows:
                raise KeyError(row_id)
            for col in fields:
                if col in ("id", "business_id", "created_at"):
                    raise ValueError(f"{col} cannot be changed")
                table.check(col)
            if "updated_at" in table.columns:
                fields["updated_at"] = clock.iso(clock.now_utc())
            row = _normalise(table, {**rows[row_id], **fields})
            self._check_unique(table, row)
            rows[row_id] = row
            _save(self.path, _load(self.path))
            return json.loads(json.dumps(row))

    def list(self, table: Table, where: dict | None = None, *, order: str | None = None,
             limit: int | None = None, offset: int = 0,
             search: tuple[tuple[str, ...], str] | None = None) -> list[dict]:
        _validate(table, where, search)
        _order(table, order)
        with _LOCK:
            rows = [r for r in self._rows(table).values() if _matches(table, r, where, search)]
            rows = _sort(table, rows, order)
            if limit is not None:
                rows = rows[offset: offset + limit]
            return json.loads(json.dumps(rows))

    def count(self, table: Table, where: dict | None = None, *,
              search: tuple[tuple[str, ...], str] | None = None) -> int:
        _validate(table, where, search)
        with _LOCK:
            return sum(1 for r in self._rows(table).values() if _matches(table, r, where, search))

    def delete(self, table: Table, row_id: str) -> bool:
        with _LOCK:
            gone = self._rows(table).pop(row_id, None) is not None
            if gone:
                _save(self.path, _load(self.path))
            return gone

    def delete_where(self, table: Table, where: dict) -> int:
        if not where:
            raise ValueError("delete_where needs a filter")
        with _LOCK:
            rows = self._rows(table)
            doomed = [rid for rid, r in rows.items() if _matches(table, r, where, None)]
            for rid in doomed:
                rows.pop(rid)
            if doomed:
                _save(self.path, _load(self.path))
            return len(doomed)


Repo = PgRepo | JsonRepo

_override: Callable[[str], Repo] | None = None


def set_factory(factory: Callable[[str], Repo] | None) -> None:
    """Tests only: force a backend regardless of DATABASE_URL."""
    global _override
    _override = factory


def for_business(business_id: str) -> Repo:
    """The CRM repo for one business. Callers that already know the business (public
    pages, webhooks, the worker) pass it; request handlers use `current()`."""
    if not business_id:
        raise ValueError("a CRM repo must be bound to a business")
    if _override is not None:
        return _override(business_id)
    return PgRepo(business_id) if db.is_enabled() else JsonRepo(business_id)


def current() -> Repo:
    """The signed-in business's repo. Raises without an identity, never guesses."""
    from business.profile import current_business_id
    return for_business(current_business_id())


# --- The cross-tenant reader ---------------------------------------------------------------

class Unscoped:
    """Reads across every business. Only crm/routing.py may use this."""

    @staticmethod
    def find(table: Table, where: dict | None = None, *, order: str | None = None,
             limit: int = 200) -> list[dict]:
        if db.is_enabled() and _override is None:
            clause, params = _pg_where(table, where, None)
            col, desc = _order(table, order)
            sql = (f"SELECT id, business_id, {', '.join(table.columns)} FROM {table.name}"
                   f" WHERE TRUE{clause} ORDER BY {col} {'DESC' if desc else 'ASC'} NULLS LAST,"
                   f" id {'DESC' if desc else 'ASC'}"
                   f" LIMIT {int(limit)}")
            with db.connect() as conn, conn.cursor() as cur:
                cur.execute(sql, params)
                return [_pg_row(table, r) for r in cur.fetchall()]
        found: list[dict] = []
        with _LOCK:
            directory = _json_dir()
            for path in sorted(directory.glob("*.json")) if directory.exists() else []:
                rows = _load(path).get(table.name, {})
                found.extend(r for r in rows.values() if _matches(table, r, where, None))
        return json.loads(json.dumps(_sort(table, found, order)[:limit]))
