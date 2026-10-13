"""Content beyond the campaign agent: a post's video (a reel made from photos, or the owner's
own finished video), the business's music for reels, flash offers and translations.
Signed-in only; posts are reached through the business's own store."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from business.profile import current_business_id, get_profile
from media import music, reels
from store import get_store

router = APIRouter()


def _post(post_id: str) -> dict:
    post = get_store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    return post


def _editable(post: dict) -> None:
    if post["status"] in ("publishing", "published"):
        raise HTTPException(409, "This post has already gone out.")


class ReelIn(BaseModel):
    captions: list[str] | None = Field(default=None, max_length=reels.MAX_PHOTOS)
    publish_as: str = "reel"
    photos: list[str] | None = Field(default=None, max_length=reels.MAX_PHOTOS)   # refs from GET .../video
    ai: bool = False             # let the AI director choose, order, frame and caption
    music_id: str | None = None


def _public_candidate(c: dict) -> dict:
    return {k: c[k] for k in ("ref", "kind", "label", "url")}


@router.get("/api/posts/{post_id}/video")
def video_info(post_id: str) -> dict:
    post = _post(post_id)
    bid = current_business_id()
    pool = reels.candidates(post, bid)
    return {"video": reels.info(post), "photos_available": len(pool),
            "photos": [_public_candidate(c) for c in pool],
            "default_photos": [c["ref"] for c in pool[:reels.DEFAULT_SCENES]],
            "suggested_captions": reels.default_captions(post),
            "music": [music.public(t) for t in music.list_tracks(bid)],
            "max_photos": reels.MAX_PHOTOS}


@router.post("/api/posts/{post_id}/reel")
def make_reel(post_id: str, body: ReelIn) -> dict:
    post = _post(post_id)
    _editable(post)
    bid = current_business_id()
    try:
        updated = reels.start_reel(get_store(), post, bid, get_profile(bid), captions=body.captions,
                                   publish_as=body.publish_as, photos=body.photos, ai=body.ai,
                                   music_id=body.music_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"video": reels.info(get_store().get_post(post_id) or updated)}


# --- Music for reels (the business's own tracks) ------------------------------------------

@router.get("/api/music")
def music_tracks() -> dict:
    return {"tracks": [music.public(t) for t in music.list_tracks(current_business_id())],
            "rights_text": music.RIGHTS_TEXT}


@router.post("/api/music")
async def add_music(file: UploadFile = File(...), rights: bool = Form(False)) -> dict:
    blob = await file.read()
    try:
        track = music.save_track(current_business_id(), file.filename or "music", file.content_type or "", blob,
                                 rights=rights)
    except music.MusicError as exc:
        raise HTTPException(400, str(exc)) from exc
    return music.public(track)


@router.delete("/api/music/{track_id}")
def delete_music(track_id: str) -> dict:
    if not music.delete_track(current_business_id(), track_id):
        raise HTTPException(404, "no such track")
    return {"ok": True}


VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mpeg", ".mpg")


async def receive_video(file: UploadFile, into: Path | None = None) -> Path:
    """Stream an uploaded video to disk in 1 MB pieces (never whole in memory), refusing
    anything that isn't a video or is over the size limit. Some phones send no content type
    (or a generic one), so the file's extension counts too."""
    suffix = Path(file.filename or "upload.mp4").suffix.lower() or ".mp4"
    if (file.content_type or "") not in reels.UPLOAD_TYPES and suffix not in VIDEO_SUFFIXES:
        raise HTTPException(400, "Upload an MP4 or MOV video.")
    if into is not None:
        into.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(suffix=suffix if suffix in VIDEO_SUFFIXES else ".mp4", dir=into)
    os.close(fd)
    tmp = Path(name)
    size = 0
    with tmp.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > reels.MAX_UPLOAD_BYTES:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"That video is over {reels.MAX_UPLOAD_BYTES // 1024 // 1024} MB. "
                                         "Export a shorter or smaller version.")
            out.write(chunk)
    if size == 0:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "That file is empty.")
    return tmp


@router.post("/api/posts/{post_id}/video")
async def upload_video(post_id: str, file: UploadFile = File(...), publish_as: str = Form("reel"),
                       fit: str = Form("fill")) -> dict:
    post = _post(post_id)
    _editable(post)
    tmp = await receive_video(file)
    reels.save_upload(get_store(), post, tmp, publish_as=publish_as, fit=fit)
    return {"video": reels.info(get_store().get_post(post_id))}


@router.get("/api/posts/{post_id}/video/covers")
def video_covers(post_id: str) -> dict:
    post = _post(post_id)
    try:
        found = reels.covers(post)
    except ValueError as exc:
        raise HTTPException(500, str(exc)) from exc
    return {"covers": [{"at": c["at"], "url": f"/media/{post_id}/covers/{i}.jpg?v={Path(c['path']).stem}"}
                       for i, c in enumerate(found)],
            "cover_at": (reels.info(post) or {}).get("cover_at")}


@router.get("/media/{post_id}/covers/{number}.jpg")
def video_cover_file(post_id: str, number: int):
    found = reels.covers(_post(post_id))
    if not 0 <= number < len(found):
        raise HTTPException(404, "no such frame")
    return FileResponse(found[number]["path"], media_type="image/jpeg")


class CoverIn(BaseModel):
    at: float = Field(ge=0)


@router.put("/api/posts/{post_id}/video/cover")
def set_video_cover(post_id: str, body: CoverIn) -> dict:
    post = _post(post_id)
    _editable(post)
    try:
        return {"video": reels.info(reels.set_cover(get_store(), post, body.at))}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class PublishAsIn(BaseModel):
    publish_as: str


@router.put("/api/posts/{post_id}/video")
def set_publish_as(post_id: str, body: PublishAsIn) -> dict:
    post = _post(post_id)
    _editable(post)
    if not reels.info(post):
        raise HTTPException(404, "This post has no video.")
    try:
        return {"video": reels.info(reels.set_publish_as(get_store(), post_id, body.publish_as))}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/api/posts/{post_id}/video")
def delete_video(post_id: str) -> dict:
    post = _post(post_id)
    _editable(post)
    reels.remove(get_store(), post)
    return {"video": None}


@router.get("/media/{post_id}/video.mp4")
def video_file(post_id: str):
    v = reels.ready_video(_post(post_id))
    if not v:
        raise HTTPException(404, "no video")
    return FileResponse(v["path"], media_type="video/mp4", headers={"Cache-Control": "no-store"})


@router.get("/media/{post_id}/video.jpg")
def video_poster(post_id: str):
    v = reels.info(_post(post_id)) or {}
    if not v.get("poster") or not Path(v["poster"]).exists():
        raise HTTPException(404, "no cover")
    return FileResponse(v["poster"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


# --- Flash offers ---------------------------------------------------------------------------

class FlashIn(BaseModel):
    offer: str = Field(max_length=120)
    terms: str = Field(max_length=300)
    ends_on: str
    platforms: list[str] = Field(min_length=1, max_length=3)
    how_to_claim: str = Field(default="", max_length=200)


@router.post("/api/campaigns/flash")
def flash_offer(body: FlashIn):
    """Write a same-week flash offer with the campaign agent, streamed like the chat."""
    import json
    from datetime import date
    from zoneinfo import ZoneInfo

    from fastapi.responses import StreamingResponse

    from campaigns import agent
    from content import flash
    from core import clock
    bid = current_business_id()
    profile = get_profile(bid)
    today = clock.now_utc().astimezone(ZoneInfo(profile.get("timezone") or "Australia/Sydney")).date()
    try:
        ends = date.fromisoformat(body.ends_on)
    except ValueError as exc:
        raise HTTPException(400, "The end date must be YYYY-MM-DD.") from exc
    form = flash.FlashForm(offer=body.offer, terms=body.terms, ends_on=ends, platforms=body.platforms,
                           how_to_claim=body.how_to_claim)
    problems = flash.validate(form, today)
    if problems:
        raise HTTPException(400, " ".join(problems))
    brief = flash.brief(form, today)

    def events():
        for kind, data in agent.stream_message(brief, business_id=bid, origin="flash"):
            yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --- Languages ------------------------------------------------------------------------------

class TranslateIn(BaseModel):
    language: str = Field(max_length=8)


@router.post("/api/posts/{post_id}/translate")
def translate_post(post_id: str, body: TranslateIn) -> dict:
    """Translate a post's captions (after the English passed the rules), checked for numbers."""
    from content import translate
    post = _post(post_id)
    _editable(post)
    bid = current_business_id()
    try:
        result = translate.translate(post, body.language, get_profile(bid)["name"])
    except translate.TranslationError as exc:
        raise HTTPException(422, str(exc)) from exc
    creative = dict(post.get("creative") or {})
    creative["translations"] = {**(creative.get("translations") or {}), body.language: result}
    updated = get_store().update_post(post_id, creative=creative)
    return {"translations": updated["creative"]["translations"], "publish_language": creative.get("publish_language") or "en"}


class LanguageIn(BaseModel):
    publish_language: str = Field(max_length=24)


@router.put("/api/posts/{post_id}/language")
def set_language(post_id: str, body: LanguageIn) -> dict:
    from content import translate
    post = _post(post_id)
    _editable(post)
    creative = dict(post.get("creative") or {})
    translations = creative.get("translations") or {}
    choice = body.publish_language
    lang = choice.split(":", 1)[1] if choice.startswith("bilingual:") else choice
    if choice != "en" and lang not in translations:
        raise HTTPException(400, "Translate the post into that language first.")
    problems = translate.fits(post, choice, translations)
    if problems:
        raise HTTPException(400, "Too long to post in both languages: " + "; ".join(problems) + ". Post in one language instead.")
    creative["publish_language"] = choice
    get_store().update_post(post_id, creative=creative)
    return {"publish_language": choice}
