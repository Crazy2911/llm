from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import MEDIA_CACHE_DIR, SAMPLE_DATA_DIR, STATE_DIR

router = APIRouter(prefix="/api/media", tags=["media"])


def _safe_resolve(base: Path, rel: str) -> Path:
    target = (base / rel).resolve()
    if not str(target).startswith(str(base.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Media file not found")
    return target


@router.get("/blobs/{path:path}")
async def serve_blob(path: str):
    file_path = _safe_resolve(STATE_DIR / "blobs", path)
    return FileResponse(file_path)


@router.get("/movies/{filename}")
async def serve_movie(filename: str):
    file_path = _safe_resolve(MEDIA_CACHE_DIR / "movies", filename)
    return FileResponse(
        file_path,
        media_type="video/mp4",
        headers={"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=3600"},
    )


@router.get("/sample/{filename}")
async def serve_sample(filename: str):
    file_path = _safe_resolve(SAMPLE_DATA_DIR, filename)
    return FileResponse(file_path)
