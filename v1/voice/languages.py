"""Languages a call can be answered in: what the caller's speech is recognised as, and which
voice reads the AI's replies.

`verified` is honest: English (Australia) is what this was built and tested in. The others
are configured from the providers' published language lists but haven't been tried on a
real phone line yet, so the UI says so. In the browser test call, recognition and speech
are the browser's own (Chrome and Edge support all of these; voices depend on the device).
"""

from __future__ import annotations

LANGUAGES: dict[str, dict] = {
    "en-AU": {"label": "English (Australia)", "say_voice": "Polly.Olivia-Neural", "gather": "en-AU", "verified": True},
    "hi-IN": {"label": "Hindi", "say_voice": "Polly.Kajal-Neural", "gather": "hi-IN", "verified": False},
    "pa-IN": {"label": "Punjabi", "say_voice": "Google.pa-IN-Standard-A", "gather": "pa-IN", "verified": False},
    "ur-IN": {"label": "Urdu", "say_voice": "Google.ur-IN-Standard-A", "gather": "ur-IN", "verified": False},
    "te-IN": {"label": "Telugu", "say_voice": "Google.te-IN-Standard-A", "gather": "te-IN", "verified": False},
    "ta-IN": {"label": "Tamil", "say_voice": "Google.ta-IN-Standard-A", "gather": "ta-IN", "verified": False},
    "bn-IN": {"label": "Bengali", "say_voice": "Google.bn-IN-Standard-A", "gather": "bn-IN", "verified": False},
    "si-LK": {"label": "Sinhala", "say_voice": None, "gather": "si-LK", "verified": False},
}
DEFAULT = "en-AU"


def get(code: str | None) -> dict:
    return LANGUAGES.get(code or DEFAULT, LANGUAGES[DEFAULT]) | {"code": code if code in LANGUAGES else DEFAULT}


def options() -> list[dict]:
    return [{"code": c, **v} for c, v in LANGUAGES.items()]
