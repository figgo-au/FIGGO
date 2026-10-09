"""The AI on the phone: the browser test call, the call log, phone numbers, and Twilio's
webhooks for a real line (public, signature-checked)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

import config
from crm import routing
from crm.phone import display, to_e164
from crm.repo import Conflict, current, for_business
from crm.tables import CALLS, PHONE_NUMBERS
from integrations import twilio_voice
from routers.crm import errors
from routers.public import public
from voice import languages, session

router = APIRouter()


# --- the browser test call (signed in) -------------------------------------------------------

class StartIn(BaseModel):
    language: str = languages.DEFAULT


class TurnIn(BaseModel):
    text: str = Field(max_length=2000)


@router.get("/api/voice/languages")
def voice_languages() -> dict:
    return {"languages": languages.options()}


@router.post("/api/voice/sessions")
def start_session(body: StartIn) -> dict:
    call = session.start(current(), provider="browser", language=body.language, is_test=True, caller_name="Test call")
    return {"call_id": call["id"], "greeting": call["greeting"], "language": call["language"],
            "voice": languages.get(call["language"])}


@router.post("/api/voice/sessions/{call_id}/turn")
def session_turn(call_id: str, body: TurnIn) -> dict:
    with errors():
        return session.turn(current(), call_id, body.text)


@router.post("/api/voice/sessions/{call_id}/end")
def end_session(call_id: str) -> dict:
    repo = current()
    with errors():
        return session.summary_row(repo, session.end(repo, call_id))


# --- the call log ----------------------------------------------------------------------------

@router.get("/api/calls")
def list_calls(status: str | None = None, include_tests: bool = True, limit: int = Query(100, ge=1, le=300)) -> dict:
    repo = current()
    where: dict = {}
    if status:
        where["status"] = status
    if not include_tests:
        where["is_test"] = False
    rows = repo.list(CALLS, where, order="-started_at", limit=limit)
    return {"calls": [session.summary_row(repo, c) for c in rows]}


@router.get("/api/calls/{call_id}")
def get_call(call_id: str) -> dict:
    repo = current()
    call = repo.get(CALLS, call_id)
    if call is None:
        raise HTTPException(404, "unknown call")
    return session.summary_row(repo, call)


# --- phone numbers ------------------------------------------------------------------------------

class NumberIn(BaseModel):
    number: str = Field(max_length=40)
    language: str = languages.DEFAULT


@router.get("/api/phone-numbers")
def list_numbers(request: Request) -> dict:
    base = config.APP_URL or str(request.base_url).rstrip("/")
    rows = current().list(PHONE_NUMBERS, order="created_at")
    return {"numbers": [{**n, "display": display(n["e164"])} for n in rows], "twilio_configured": bool(config.TWILIO_AUTH_TOKEN),
            "webhook_url": f"{base}/hooks/twilio/voice", "status_url": f"{base}/hooks/twilio/voice/status",
            "app_url_set": bool(config.APP_URL)}


@router.post("/api/phone-numbers")
def add_number(body: NumberIn) -> dict:
    e164 = to_e164(body.number)
    if not e164:
        raise HTTPException(400, "That doesn't look like a phone number.")
    if body.language not in languages.LANGUAGES:
        raise HTTPException(400, "Unknown language.")
    if routing.business_for_number(e164):
        raise HTTPException(409, "That number is already connected to a business.")
    try:
        return current().insert(PHONE_NUMBERS, {"e164": e164, "language": body.language})
    except Conflict as exc:
        raise HTTPException(409, "That number is already connected to a business.") from exc


class NumberPatch(BaseModel):
    language: str | None = None
    voice_enabled: bool | None = None


@router.patch("/api/phone-numbers/{number_id}")
def patch_number(number_id: str, body: NumberPatch) -> dict:
    fields = body.model_dump(exclude_unset=True)
    if "language" in fields and fields["language"] not in languages.LANGUAGES:
        raise HTTPException(400, "Unknown language.")
    with errors():
        return current().update(PHONE_NUMBERS, number_id, **fields)


# --- Twilio (public, signature-checked) ---------------------------------------------------------

def _public_url(request: Request) -> str:
    if config.APP_URL:
        return config.APP_URL + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return str(request.url)


async def _verified_form(request: Request) -> dict[str, str]:
    form = {k: str(v) for k, v in (await request.form()).items()}
    if not twilio_voice.is_valid(_public_url(request), form, request.headers.get("x-twilio-signature")):
        raise HTTPException(403, "bad signature")
    return form


def _twiml(xml: str) -> Response:
    return Response(content=xml, media_type="application/xml")


def _base(request: Request) -> str:
    return config.APP_URL or str(request.base_url).rstrip("/")


@router.post(public("/hooks/twilio/voice"))
async def twilio_incoming(request: Request):
    form = await _verified_form(request)
    found = routing.business_for_number(form.get("To", ""))
    if found is None:
        return _twiml(twilio_voice.say_and_hang_up("Sorry, this number isn't set up yet. Goodbye."))
    business_id, number = found
    repo = for_business(business_id)
    if not number.get("voice_enabled", True):
        return _twiml(twilio_voice.say_and_hang_up("Sorry, no one can take your call right now. Please try again later."))
    existing = repo.list(CALLS, {"provider": "twilio", "external_id": form.get("CallSid", "")}, limit=1)
    call = existing[0] if existing else session.start(
        repo, provider="twilio", from_number=form.get("From"), to_number=form.get("To"),
        external_id=form.get("CallSid"), language=number.get("language") or languages.DEFAULT)
    lang = languages.get(call["language"])
    text = call.get("greeting") or next((t["text"] for t in call["transcript"] if t["who"] == "ai"), "Hello?")
    action = f"{_base(request)}/hooks/twilio/voice/turn?call={call['id']}"
    return _twiml(twilio_voice.gather(text, action=action, language=lang["gather"], voice=lang["say_voice"],
                                      silence_redirect=f"{action}&silence=1"))


@router.post(public("/hooks/twilio/voice/turn"))
async def twilio_turn(request: Request, call: str, silence: int = 0):
    form = await _verified_form(request)
    found = routing.business_for_number(form.get("To", ""))
    if found is None:
        return _twiml(twilio_voice.say_and_hang_up("Goodbye."))
    repo = for_business(found[0])
    row = repo.get(CALLS, call)
    if row is None or row.get("external_id") != form.get("CallSid"):
        raise HTTPException(404, "unknown call")
    lang = languages.get(row["language"])
    action = f"{_base(request)}/hooks/twilio/voice/turn?call={row['id']}"
    said = form.get("SpeechResult", "").strip()
    if not said:
        if silence:
            quiet = sum(1 for t in row["transcript"] if t["who"] == "ai" and t["text"].startswith("Are you still there"))
            if quiet >= 1:
                session.end(repo, row["id"])
                return _twiml(twilio_voice.say_and_hang_up("I'll let you go. Thanks for calling, goodbye.",
                                                           language=lang["gather"], voice=lang["say_voice"]))
        text = "Are you still there? Take your time."
        session._append(repo, row["id"], "ai", text)
        return _twiml(twilio_voice.gather(text, action=action, language=lang["gather"], voice=lang["say_voice"],
                                          silence_redirect=f"{action}&silence=1"))
    try:
        result = session.turn(repo, row["id"], said)
    except ValueError:
        return _twiml(twilio_voice.say_and_hang_up("Thanks for calling, goodbye."))
    return _twiml(twilio_voice.gather(result["reply"], action=action, language=lang["gather"], voice=lang["say_voice"],
                                      silence_redirect=f"{action}&silence=1"))


@router.post(public("/hooks/twilio/voice/status"))
async def twilio_status(request: Request):
    form = await _verified_form(request)
    found = routing.business_for_number(form.get("To", ""))
    if found is None:
        return {"ok": True}
    repo = for_business(found[0])
    rows = repo.list(CALLS, {"provider": "twilio", "external_id": form.get("CallSid", "")}, limit=1)
    if rows and form.get("CallStatus") in ("completed", "busy", "no-answer", "failed", "canceled"):
        status = "completed" if form["CallStatus"] == "completed" else ("failed" if form["CallStatus"] == "failed" else "missed")
        duration = int(form["CallDuration"]) if form.get("CallDuration", "").isdigit() else None
        session.end(repo, rows[0]["id"], status=status, duration_s=duration)
    return {"ok": True}
