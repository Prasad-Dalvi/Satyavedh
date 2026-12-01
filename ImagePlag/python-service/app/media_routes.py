"""HTTP endpoints for combined video and audio analysis."""

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .audio_plag.engine import (
    MAX_DURATION_SECONDS,
    AudioDecodeError,
    analyze_audio_file,
    create_fingerprint,
    decode_audio,
)
from .media_analysis import MAX_VIDEO_SECONDS, analyze_video_file

router = APIRouter(prefix="/media", tags=["combined media"])
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".webm"}
MAX_VIDEO_SIZE = 200 * 1024 * 1024
MAX_AUDIO_SIZE = 100 * 1024 * 1024


def _save_upload(upload: UploadFile, allowed_extensions: set[str], max_bytes: int) -> str:
    if not upload.filename:
        raise HTTPException(400, "No file provided")

    extension = Path(upload.filename).suffix.lower()
    if extension not in allowed_extensions:
        raise HTTPException(
            400,
            f"Unsupported file type '{extension}'. Allowed: {sorted(allowed_extensions)}",
        )

    handle = tempfile.NamedTemporaryFile(suffix=extension, delete=False)
    path = handle.name
    size = 0
    try:
        with handle:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        413,
                        f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit",
                    )
                handle.write(chunk)
    except Exception:
        if os.path.exists(path):
            os.remove(path)
        raise
    return path


def _parse_references(value: str, field_name: str, limit: int) -> list[dict]:
    import json

    try:
        references = json.loads(value)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, f"{field_name} must be valid JSON") from exc
    if not isinstance(references, list) or len(references) > limit:
        raise HTTPException(400, f"{field_name} must be a list of at most {limit} items")
    if not all(isinstance(reference, dict) for reference in references):
        raise HTTPException(400, f"{field_name} entries must be objects")
    return references


@router.post("/audio/fingerprint")
def fingerprint_audio(file: UploadFile = File(...)):
    path = _save_upload(file, AUDIO_EXTENSIONS, MAX_AUDIO_SIZE)
    try:
        samples, duration = decode_audio(path)
        if duration > MAX_DURATION_SECONDS:
            raise HTTPException(400, "Audio must not exceed 5 minutes")
        return {
            "duration_seconds": round(duration, 2),
            **create_fingerprint(samples),
        }
    except AudioDecodeError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        if os.path.exists(path):
            os.remove(path)


@router.post("/audio/analyze")
def analyze_audio(
    file: UploadFile = File(...),
    audio_references: str = Form("[]"),
):
    references = _parse_references(audio_references, "audio_references", 50)
    path = _save_upload(file, AUDIO_EXTENSIONS, MAX_AUDIO_SIZE)
    try:
        try:
            return analyze_audio_file(path, references)
        except AudioDecodeError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (OSError, RuntimeError, ValueError) as exc:
            raise HTTPException(503, f"Audio analysis failed: {exc}") from exc
    finally:
        if os.path.exists(path):
            os.remove(path)


@router.post("/video/analyze")
def analyze_video(
    file: UploadFile = File(...),
    mode: str = Form(...),
    image_references: str = Form("[]"),
    audio_references: str = Form("[]"),
):
    if mode not in {"visual", "audio", "both"}:
        raise HTTPException(400, "mode must be visual, audio, or both")
    images = _parse_references(image_references, "image_references", 200)
    audios = _parse_references(audio_references, "audio_references", 50)
    path = _save_upload(file, VIDEO_EXTENSIONS, MAX_VIDEO_SIZE)
    try:
        try:
            return analyze_video_file(path, mode, images, audios)
        except ValueError as exc:
            status = 400 if str(exc).startswith("Video duration") else 422
            raise HTTPException(status, str(exc)) from exc
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, f"Video analysis failed: {exc}") from exc
    finally:
        if os.path.exists(path):
            os.remove(path)
