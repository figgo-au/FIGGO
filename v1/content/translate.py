"""Multilingual posts: Hindi, Punjabi, Urdu, Telugu, Tamil, Sinhala, Bengali.

The pipeline decision ("translate after", not "write in"): the English post is written and
passes rules.py first, exactly as today. Translation is a second, separate step, so:
- every safety check keeps running on the version the rules were written for;
- the owner sees a back-translation ("what it says in English") before choosing to post it;
- a translation can never introduce a figure: every number in the English must appear in
  the translation and no other number may (after turning Devanagari, Gurmukhi, Bengali,
  Telugu, Tamil, Sinhala and Arabic-Indic digits into 0-9). A mismatch is refused. A number
  the English spells out ("seven days") may be written in digits in the translation.

Stored on the post (no migration): creative["translations"][lang] and
creative["publish_language"] = "en" | "<lang>" | "bilingual:<lang>". Hashtags stay as they
are (Latin); words on the image stay English.
"""

from __future__ import annotations

import re

import config
from campaigns.rules import FACEBOOK_MAX, GOOGLE_BUSINESS_MAX, INSTAGRAM_CAPTION_MAX
from core import claude, clock
from crm.settings import LANGUAGES

FIELDS = ("instagram_caption", "facebook_post", "google_business_post")

# Unicode decimal digit blocks used by the scope's languages, mapped to ASCII.
_DIGIT_BLOCKS = [0x0966, 0x0A66, 0x09E6, 0x0C66, 0x0BE6, 0x0DE6, 0x0660, 0x06F0]
_DIGITS = {chr(base + i): str(i) for base in _DIGIT_BLOCKS for i in range(10)}
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def ascii_digits(text: str) -> str:
    return "".join(_DIGITS.get(ch, ch) for ch in text or "")


def numbers(text: str) -> list[str]:
    """Every number in `text`, as ASCII digits with separators removed ("2,300" -> "2300")."""
    return sorted(m.group(0).replace(",", "") for m in _NUM.finditer(ascii_digits(text)))


# Numbers the English may spell out ("over the next seven days") that a translation writes
# in digits ("7 दिन"). Counted as present in the English, so that isn't refused as an added
# figure. "one" and "zero" are left out: "the one we get asked about" is not a number, and
# accepting a stray 1 for it would let an invented figure through.
_WORDS = {w: str(i) for i, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split(), start=2)}
_WORDS |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90"}
_WORD = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.IGNORECASE)


def spelled_numbers(text: str) -> list[str]:
    """Numbers written as English words, as digits ("seven days" -> ["7"])."""
    return [_WORDS[m.group(1).lower()] for m in _WORD.finditer(text or "")]


def number_problems(english: str, translated: str) -> list[str]:
    en, tr = numbers(english), numbers(translated)
    spelled = spelled_numbers(english)
    problems = []
    missing = [n for n in set(en) if en.count(n) > tr.count(n)]
    extra = [n for n in set(tr) if tr.count(n) > en.count(n) + spelled.count(n)]
    if missing:
        problems.append(f"the translation lost {', '.join(sorted(missing))}")
    if extra:
        problems.append(f"the translation added {', '.join(sorted(extra))}, which the English doesn't say")
    return problems


SCHEMA = {
    "type": "object",
    "properties": {
        "instagram_caption": {"type": "string"},
        "facebook_post": {"type": "string"},
        "google_business_post": {"type": "string"},
        "back_translation": {"type": "string", "description": "A plain English rendering of your instagram_caption, for the owner to check."},
    },
    "required": ["instagram_caption", "facebook_post", "google_business_post", "back_translation"],
    "additionalProperties": False,
}

SYSTEM = """You translate an Australian business's social media posts for its customers who read {language}.

- Write natural, warm {language} as a local would, not a word-for-word rendering. Use the script people normally use for {language}.
- Keep every number, price, percentage, date, time, phone number, address and name exactly as written, using the same digits (0-9). Never add a number, a claim, an offer or an emoji that isn't in the English.
- Keep brand names, suburb names and street names in English letters.
- Leave out hashtags; they're added separately.
- If a field is empty, return it empty.
- back_translation: translate your instagram_caption back into plain English, honestly, so the owner can check it."""


class TranslationError(Exception):
    pass


def translate(post: dict, lang: str, business_name: str) -> dict:
    """Translate a post's captions into `lang`. Raises TranslationError if it fails checks."""
    if lang not in LANGUAGES or lang == "en":
        raise TranslationError("Choose one of the supported languages.")
    source = {f: (post.get(f) or "") for f in FIELDS}
    if not any(source.values()):
        raise TranslationError("This post has no captions to translate.")
    payload = "\n\n".join(f"<{f}>\n{source[f]}\n</{f}>" for f in FIELDS)
    try:
        found, usage = claude.structured(
            system=SYSTEM.format(language=LANGUAGES[lang]), schema=SCHEMA, model=config.ASSISTANT_MODEL, effort="low",
            max_tokens=6000, content=f"Business: {business_name}\nTranslate into {LANGUAGES[lang]}:\n\n{payload}")
    except Exception as exc:
        raise TranslationError("The translation service didn't answer. Try again in a minute.") from exc
    problems = []
    for f in FIELDS:
        if source[f] and not found.get(f, "").strip():
            problems.append(f"{f.replace('_', ' ')} came back empty")
        elif source[f]:
            problems += [f"{f.replace('_', ' ')}: {p}" for p in number_problems(source[f], found[f])]
    if problems:
        raise TranslationError("The translation didn't keep the facts exactly (" + "; ".join(problems) + "). Try again.")
    return {**{f: found[f].strip() for f in FIELDS}, "back_translation": found["back_translation"].strip(),
            "created_at": clock.iso(clock.now_utc()), "cost_usd": round(usage.cost_usd(config.ASSISTANT_MODEL), 4)}


def text_for(post: dict, platform: str, english: str) -> str:
    """The text to publish on `platform`, honouring the post's chosen language.
    `english` is what would be published without translation (hashtags included for IG)."""
    spec = post.get("creative") or {}
    choice = spec.get("publish_language") or "en"
    if choice == "en":
        return english
    bilingual = choice.startswith("bilingual:")
    lang = choice.split(":", 1)[1] if bilingual else choice
    tr = (spec.get("translations") or {}).get(lang)
    field = {"instagram": "instagram_caption", "facebook": "facebook_post"}.get(platform, "google_business_post")
    body = (tr or {}).get(field) or ""
    if not body:
        return english
    tags = " ".join(post.get("hashtags") or []) if platform == "instagram" else ""
    english_body = post.get(field) or ""
    text = f"{body}\n\n{english_body}" if bilingual and english_body else body
    return f"{text}\n\n{tags}".strip() if tags else text


def fits(post: dict, choice: str, translations: dict) -> list[str]:
    """Would publishing in `choice` stay within each platform's length limit?"""
    probe = {**post, "creative": {**(post.get("creative") or {}), "publish_language": choice, "translations": translations}}
    problems = []
    for platform, field, limit in (("instagram", "instagram_caption", INSTAGRAM_CAPTION_MAX),
                                   ("facebook", "facebook_post", FACEBOOK_MAX),
                                   ("google_business", "google_business_post", GOOGLE_BUSINESS_MAX)):
        if platform not in (post.get("platforms") or []):
            continue
        english = post.get(field) or ""
        if platform == "instagram":
            english = f"{english}\n\n{' '.join(post.get('hashtags') or [])}".strip()
        n = len(text_for(probe, platform, english))
        if n > limit:
            problems.append(f"{platform.replace('_', ' ').title()} would be {n} characters (limit {limit})")
    return problems
