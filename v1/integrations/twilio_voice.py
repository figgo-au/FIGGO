"""Twilio Programmable Voice, without the SDK: request signatures and TwiML.

How a real call flows (routers/voice.py):
  Twilio -> POST /hooks/twilio/voice          greeting, then <Gather input="speech">
  caller speaks -> POST .../voice/turn        the AI's reply, then gather again
  call ends -> POST .../voice/status          report, verdict, timeline, bell

Every request is checked: X-Twilio-Signature is base64(HMAC-SHA1(auth token, the full public
URL + each POSTed field name and value, sorted by name)). Behind Railway's proxy the URL
Twilio signed is the public https one, so it's rebuilt from APP_URL.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from xml.sax.saxutils import escape, quoteattr

import config


def signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    payload = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def is_valid(url: str, params: dict[str, str], header: str | None, auth_token: str | None = None) -> bool:
    token = auth_token if auth_token is not None else config.TWILIO_AUTH_TOKEN
    if not token or not header:
        return False
    return hmac.compare_digest(signature(token, url, params), header)


def _say(text: str, voice: str | None, language: str) -> str:
    attrs = f" voice={quoteattr(voice)}" if voice else ""
    lang = f" language={quoteattr(language)}" if not voice or voice.startswith("Google.") else ""
    return f"<Say{attrs}{lang}>{escape(text)}</Say>"


def gather(text: str, *, action: str, language: str, voice: str | None, silence_redirect: str) -> str:
    """Say `text`, then listen for the caller's answer; if they say nothing, go to silence_redirect."""
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response>"
            f"<Gather input=\"speech\" action={quoteattr(action)} method=\"POST\" language={quoteattr(language)}"
            " speechTimeout=\"auto\" timeout=\"6\" actionOnEmptyResult=\"false\">"
            f"{_say(text, voice, language)}</Gather>"
            f"<Redirect method=\"POST\">{escape(silence_redirect)}</Redirect></Response>")


def say_and_hang_up(text: str, *, language: str = "en-AU", voice: str | None = None) -> str:
    return f"<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response>{_say(text, voice or config.TWILIO_VOICE, language)}<Hangup/></Response>"
