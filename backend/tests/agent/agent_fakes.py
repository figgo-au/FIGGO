"""Fakes for the agent's tests: a scripted chat model, and in-memory sessions and listing
requests tables.

ScriptedModel replaces llm._send, the one network call, and answers with chunks shaped
like OpenAI's stream, so every test also runs the real stream-reading code (llm.assemble).
"""

from __future__ import annotations

import copy
import json
import uuid
from datetime import datetime, timedelta, timezone

import listing_requests
from agent import credits, llm, outputs, sessions


def say(text: str) -> dict:
    """A scripted answer in words."""
    return {"text": text}


def use(*calls: tuple[str, dict | str], text: str = "") -> dict:
    """A scripted answer that calls tools: use(("get_context", {})). Arguments may be a
    dict or raw text (to send invalid JSON)."""
    return {"text": text, "calls": list(calls)}


class ScriptedModel:
    """Answers each request with the next scripted answer, and keeps every request."""

    def __init__(self, monkeypatch, *answers: dict, repeat_last: bool = False):
        self.answers = list(answers)
        self.repeat_last = repeat_last
        self.requests: list[dict] = []
        monkeypatch.setattr(llm, "_send", self._send)

    def _send(self, request: dict):
        self.requests.append(copy.deepcopy(request))
        if not self.answers:
            raise AssertionError("the model was asked more times than the script allows")
        answer = self.answers[0] if (self.repeat_last and len(self.answers) == 1) \
            else self.answers.pop(0)
        return iter(self._chunks(answer))

    @staticmethod
    def _chunks(answer: dict) -> list[dict]:
        chunks = []
        text = answer.get("text", "")
        for i in range(0, len(text), 7):                 # text in small pieces, as streamed
            chunks.append({"choices": [{"delta": {"content": text[i:i + 7]}}]})
        for n, (name, arguments) in enumerate(answer.get("calls", [])):
            raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
            half = len(raw) // 2                          # arguments in two pieces, as OpenAI does
            chunks.append({"choices": [{"delta": {"tool_calls": [
                {"index": n, "id": f"call_{uuid.uuid4().hex[:6]}",
                 "function": {"name": name, "arguments": raw[:half]}}]}}]})
            chunks.append({"choices": [{"delta": {"tool_calls": [
                {"index": n, "function": {"arguments": raw[half:]}}]}}]})
        finish = "tool_calls" if answer.get("calls") else "stop"
        chunks.append({"choices": [{"delta": {}, "finish_reason": finish}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
        return chunks


class SessionsTable:
    """figgo.agent_sessions in memory, with the same rules as the SQL: every call names the
    business, and one turn at a time."""

    def __init__(self, monkeypatch):
        self.rows: dict[str, dict] = {}
        for name in ("create", "get", "list_for", "begin_turn", "end_turn"):
            monkeypatch.setattr(sessions, name, getattr(self, name))

    def _shown(self, row: dict) -> dict:
        shown = copy.deepcopy(row)
        shown.pop("business_id")
        return shown

    def create(self, business_id, product_id, user_id):
        now = datetime.now(timezone.utc)
        row = {"id": str(uuid.uuid4()), "business_id": business_id, "product_id": product_id,
               "started_by": user_id, "messages": [], "usage": {}, "model": None,
               "turn_started_at": None, "created_at": now, "updated_at": now}
        self.rows[row["id"]] = row
        return self._shown(row)

    def _row(self, business_id, session_id):
        row = self.rows.get(session_id)
        return row if row and row["business_id"] == business_id else None

    def get(self, business_id, session_id):
        row = self._row(business_id, session_id)
        return self._shown(row) if row else None

    def list_for(self, business_id, product_id):
        return [self._shown(r) for r in self.rows.values()
                if r["business_id"] == business_id and r["product_id"] == product_id]

    def begin_turn(self, business_id, session_id):
        row = self._row(business_id, session_id)
        if row is None or row["turn_started_at"] is not None:
            return None
        row["turn_started_at"] = datetime.now(timezone.utc)
        return self._shown(row)

    def end_turn(self, business_id, session_id, messages=None, usage=None, model=None):
        row = self._row(business_id, session_id)
        assert row is not None, "end_turn on a session this business doesn't have"
        row["turn_started_at"] = None
        if messages is not None:
            row.update(messages=copy.deepcopy(messages), usage=usage or {}, model=model)


class RequestsTable:
    """figgo.listing_requests in memory (listing_requests.save and list_for), with the same
    rules as the SQL: every call names the business, and a product has at most one waiting
    request, so saving again replaces it."""

    def __init__(self, monkeypatch):
        self.rows: list[dict] = []
        monkeypatch.setattr(listing_requests, "save", self.save)
        monkeypatch.setattr(listing_requests, "list_for", self.list_for)
        monkeypatch.setattr(listing_requests, "set_status", self.set_status)
        monkeypatch.setattr(listing_requests, "discard_waiting", self.discard_waiting)

    def discard_waiting(self, business_id, product_id):
        before = len(self.rows)
        self.rows = [r for r in self.rows
                     if (r["business_id"], r["product_id"], r["status"]) != (business_id, product_id, "waiting")]
        return len(self.rows) < before

    def _now(self):
        # Always later than the last change, as the database's are (Windows' clock can give
        # two saves the same time).
        now = datetime.now(timezone.utc)
        last = max((r["updated_at"] for r in self.rows), default=None)
        return max(now, last + timedelta(microseconds=1)) if last else now

    def save(self, business_id, product_id, user_id, choices):
        now = self._now()
        for row in self.rows:
            if (row["business_id"], row["product_id"], row["status"]) == (business_id, product_id, "waiting"):
                row.update(choices=copy.deepcopy(choices), requested_by=user_id, updated_at=now)
                return self._shown(row)
        row = {"id": str(uuid.uuid4()), "business_id": business_id, "product_id": product_id,
               "choices": copy.deepcopy(choices), "status": "waiting", "requested_by": user_id,
               "created_at": now, "updated_at": now}
        self.rows.append(row)
        return self._shown(row)

    def list_for(self, business_id, product_id):
        return [self._shown(r) for r in reversed(self.rows)
                if (r["business_id"], r["product_id"]) == (business_id, product_id)]

    def set_status(self, business_id, request_id, was, now):
        for row in self.rows:
            if (row["business_id"], row["id"], row["status"]) == (business_id, request_id, was):
                row.update(status=now, updated_at=self._now())
                return self._shown(row)
        return None

    @staticmethod
    def _shown(row: dict) -> dict:
        return {k: copy.deepcopy(v) for k, v in row.items() if k not in ("business_id", "requested_by")}


class OutputsTable:
    """figgo.agent_outputs in memory (agent/outputs.py), with the same rules as the SQL:
    every call names the business, and a queued output is claimed only once."""

    def __init__(self, monkeypatch):
        self.rows: list[dict] = []
        for name in ("add", "for_request", "get", "claim", "update",
                     "discard_drafts", "queue_drafts"):
            monkeypatch.setattr(outputs, name, getattr(self, name))

    @staticmethod
    def _shown(row: dict) -> dict:
        return {k: copy.deepcopy(v) for k, v in row.items() if k != "business_id"}

    def _row(self, business_id, output_id):
        return next((r for r in self.rows if (r["business_id"], r["id"]) == (business_id, output_id)), None)

    def add(self, business_id, product_id, request_id, rows, status="draft"):
        now = datetime.now(timezone.utc)
        added = []
        for r in rows:
            row = {"id": str(uuid.uuid4()), "business_id": business_id, "product_id": product_id,
                   "request_id": request_id, "piece_id": r["piece_id"], "kind": r["kind"],
                   "job": copy.deepcopy(r["job"]), "prompt_by": r["prompt_by"], "status": status,
                   "maker": None, "maker_job_id": None, "storage_path": None, "content_type": None,
                   "cost_usd": None, "estimate_usd": r["estimate_usd"], "error": None,
                   "started_at": None, "created_at": now, "updated_at": now}
            self.rows.append(row)
            added.append(self._shown(row))
        return added

    def for_request(self, business_id, request_id):
        return [self._shown(r) for r in self.rows
                if (r["business_id"], r["request_id"]) == (business_id, request_id)]

    def get(self, business_id, product_id, output_id):
        row = self._row(business_id, output_id)
        return self._shown(row) if row and row["product_id"] == product_id else None

    def claim(self, business_id, output_id):
        row = self._row(business_id, output_id)
        if row is None or row["status"] != "queued":
            return None
        row.update(status="starting", started_at=datetime.now(timezone.utc))
        return self._shown(row)

    def update(self, business_id, output_id, **changes):
        row = self._row(business_id, output_id)
        assert row is not None, "update of an output this business doesn't have"
        row.update(changes)
        return self._shown(row)

    def discard_drafts(self, business_id, request_id, piece_id=None):
        self.rows = [r for r in self.rows if not (
            (r["business_id"], r["request_id"], r["status"]) == (business_id, request_id, "draft")
            and piece_id in (None, r["piece_id"]))]

    def queue_drafts(self, business_id, request_id, output_ids):
        n = 0
        for r in self.rows:
            if ((r["business_id"], r["request_id"], r["status"]) == (business_id, request_id, "draft")
                    and r["id"] in output_ids):
                r["status"] = "queued"
                n += 1
        return n


class CreditsTable:
    """figgo.agent_credit_use in memory (agent/credits.py): this month only."""

    def __init__(self, monkeypatch):
        self.rows: list[dict] = []
        for name in ("used", "use", "refund"):
            monkeypatch.setattr(credits, name, getattr(self, name))

    def used(self, business_id, month=None):
        found = {credits.IMAGE: 0, credits.VIDEO: 0}
        for r in self.rows:
            if r["business_id"] == business_id and not r["refunded"]:
                found[r["kind"]] += r["units"]
        return found

    def use(self, business_id, pieces):
        want = {credits.IMAGE: 0, credits.VIDEO: 0}
        for p in pieces:
            want[p["kind"]] += p["units"]
        problem = credits.shortfall(want, self.used(business_id))
        if problem:
            raise credits.NotEnoughCredits(problem)
        known = {r["output_id"] for r in self.rows}
        self.rows += [{**p, "business_id": business_id, "refunded": False}
                      for p in pieces if p["output_id"] not in known]

    def refund(self, business_id, output_id):
        for r in self.rows:
            if (r["business_id"], r["output_id"]) == (business_id, output_id):
                r["refunded"] = True
