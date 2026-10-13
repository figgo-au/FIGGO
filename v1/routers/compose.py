"""New post (content/compose.py) and where posts go, plus a picture post's Story placement.
Signed-in only; every post and photo is reached through the business's own store or bucket."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import brand
from business.profile import current_business_id, get_profile
from content import compose
from media import reels, story, uploads
from routers.content import receive_video
from store import get_store

router = APIRouter()


@router.get("/api/compose/targets")
def targets() -> dict:
    return compose.targets(current_business_id())


@router.post("/api/compose/photos")
async def add_photo(file: UploadFile = File(...), bucket: str = Form("")) -> dict:
    bid = current_business_id()
    if not brand.rights_acknowledged(bid):
        raise HTTPException(403, "Please confirm you have permission to use these photos first.")
    try:
        bucket, photo = compose.save_photo(bid, bucket, file.filename or "photo", file.content_type or "", await file.read())
    except uploads.UploadError as exc:
        raise HTTPException(400, str(exc)) from exc
    return compose.public_photo(bucket, photo)


def _own_photo(bucket: str, photo_id: str) -> dict:
    if not reels.own_bucket_ok(bucket, current_business_id()):
        raise HTTPException(404, "no such photo")
    photo = uploads.get_photo(bucket, photo_id)
    if photo is None or not Path(photo["path"]).exists():
        raise HTTPException(404, "no such photo")
    return photo


@router.get("/api/compose/photos/{bucket}/{photo_id}/file")
def photo_file(bucket: str, photo_id: str):
    photo = _own_photo(bucket, photo_id)
    return FileResponse(photo["path"], media_type=photo["content_type"])


@router.delete("/api/compose/photos/{bucket}/{photo_id}")
def remove_photo(bucket: str, photo_id: str) -> dict:
    _own_photo(bucket, photo_id)
    uploads.delete_photo(bucket, photo_id)
    return {"ok": True}


@router.post("/api/compose/video")
async def add_video(file: UploadFile = File(...), bucket: str = Form("")) -> dict:
    """The owner's finished video for a draft. Streamed to disk, checked, and given a still;
    it's processed for the platforms when the post is made."""
    bid = current_business_id()
    if not bucket or not reels.own_bucket_ok(bucket, bid):
        bucket = compose.new_bucket(bid)
    raw = await receive_video(file, into=compose.video_dir_for(bucket))
    try:
        return compose.public_video(compose.register_video(bucket, raw))
    except compose.ComposeError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/api/compose/video/{bucket}/{video_id}")
def remove_video(bucket: str, video_id: str) -> dict:
    if not compose.remove_video(current_business_id(), bucket, video_id):
        raise HTTPException(404, "no such video")
    return {"ok": True}


class WriteIn(BaseModel):
    note: str = Field(max_length=1500)
    platforms: list[str] = Field(min_length=1, max_length=3)
    format: str = "post"


@router.post("/api/compose/write")
def write(body: WriteIn) -> dict:
    bid = current_business_id()
    try:
        return compose.write(body.note, platforms=[p for p in compose.PLATFORMS if p in body.platforms],
                             fmt=body.format if body.format in compose.FORMATS else "post", profile=get_profile(bid))
    except compose.ComposeError as exc:
        raise HTTPException(422, str(exc)) from exc


class ComposeIn(BaseModel):
    platforms: list[str] = Field(min_length=1, max_length=3)
    format: str = "post"
    bucket: str = Field(default="", max_length=120)
    photos: list[str] = Field(default_factory=list, max_length=compose.MAX_PHOTOS)
    caption: str = Field(default="", max_length=2200)
    hashtags: list[str] = Field(default_factory=list, max_length=40)
    facebook_post: str = Field(default="", max_length=5000)
    google_business_post: str = Field(default="", max_length=1500)
    headline: str = Field(default="", max_length=80)
    when: str = "now"
    date: str = ""
    time: str = ""
    reel_ai: bool = True
    music_id: str | None = None
    video: str = Field(default="", max_length=40)       # a finished video uploaded for this draft
    fit: str = "fill"                                   # "fill" or "original" (landscape videos)


@router.post("/api/compose")
def create(body: ComposeIn) -> dict:
    bid = current_business_id()
    try:
        return compose.create(get_store(), bid, get_profile(bid), body.model_dump())
    except compose.ComposeError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:            # from the reel: a photo or music track gone missing
        raise HTTPException(400, str(exc)) from exc


# --- a picture post as a Story ------------------------------------------------------------

class PlacementIn(BaseModel):
    publish_as: str


@router.put("/api/posts/{post_id}/placement")
def placement(post_id: str, body: PlacementIn) -> dict:
    """A picture post goes out on Instagram and Facebook as a feed post or as a Story. (A
    post with a video has its own choice, on the video: routers/content.py.)"""
    store = get_store()
    post = store.get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    if post["status"] in ("publishing", "published"):
        raise HTTPException(409, "This post has already gone out.")
    if body.publish_as not in ("post", "story"):
        raise HTTPException(400, "Post it as a post or a Story.")
    creative = dict(post.get("creative") or {})
    if body.publish_as == "story":
        creative["publish_as"] = "story"
    else:
        creative.pop("publish_as", None)
    return store.update_post(post_id, creative=creative)


@router.get("/media/{post_id}/story.jpg")
def story_preview(post_id: str):
    post = get_store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    frame = story.for_post(post)
    if frame is None:
        raise HTTPException(404, "no picture")
    return FileResponse(frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
