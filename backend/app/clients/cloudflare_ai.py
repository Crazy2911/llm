from __future__ import annotations

import asyncio
import base64
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import httpx

from app.config import settings


def decode_audio_to_wav_16k_mono(audio_bytes: bytes, input_hint: str = "audio.webm") -> Optional[bytes]:
    """
    Decode browser WebM/Opus, MP3, OGG, M4A, or WAV bytes cleanly to 16 kHz mono 16-bit PCM WAV
    via FFmpeg so SciPy DSP, Cognitive pause analysis, and Whisper STT all operate on real PCM audio.
    """
    if not audio_bytes:
        return None
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return audio_bytes if audio_bytes[:4] == b"RIFF" else None

    suffix = Path(input_hint or "audio.webm").suffix or ".webm"
    try:
        with tempfile.TemporaryDirectory(prefix="kutumbos_pcm_") as tmp:
            in_p = Path(tmp) / f"in{suffix}"
            out_p = Path(tmp) / "out_16k.wav"
            in_p.write_bytes(audio_bytes)
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(in_p),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-c:a",
                    "pcm_s16le",
                    str(out_p),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
            )
            if proc.returncode == 0 and out_p.exists() and out_p.stat().st_size > 44:
                return out_p.read_bytes()
    except Exception:
        pass
    return audio_bytes if audio_bytes[:4] == b"RIFF" else None


def cloudflare_configured() -> bool:
    return bool(settings.cloudflare_account_id.strip() and settings.cloudflare_api_token.strip())


async def transcribe_audio_whisper(
    audio_bytes: bytes,
    filename: str = "audio.webm",
) -> Optional[str]:
    """
    Transcribe uploaded voice audio using Cloudflare Workers AI `@cf/openai/whisper`
    when `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` are configured.
    """
    if not cloudflare_configured() or not audio_bytes:
        return None

    wav_bytes = await asyncio.to_thread(decode_audio_to_wav_16k_mono, audio_bytes, filename)
    payload_bytes = wav_bytes or audio_bytes
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{settings.cloudflare_account_id.strip()}/ai/run/@cf/openai/whisper"
    )
    headers = {
        "Authorization": f"Bearer {settings.cloudflare_api_token.strip()}",
        "Content-Type": "application/octet-stream",
    }
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, headers=headers, content=payload_bytes)
            if resp.status_code == 200:
                data = resp.json()
                text = (
                    (data.get("result") or {}).get("text")
                    or data.get("text")
                    or ""
                )
                cleaned = str(text).strip()
                if cleaned:
                    return cleaned
    except Exception:
        pass
    return None


async def generate_flux_scene_image(
    prompt: str,
    num_steps: int = 4,
) -> Optional[bytes]:
    """
    Generate a high-resolution storybook scene illustration via Cloudflare Workers AI
    `@cf/black-forest-labs/flux-1-schnell` when Cloudflare credentials are configured.
    """
    if not cloudflare_configured() or not prompt.strip():
        return None

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{settings.cloudflare_account_id.strip()}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    headers = {
        "Authorization": f"Bearer {settings.cloudflare_api_token.strip()}",
        "Content-Type": "application/json",
    }
    body = {
        "prompt": prompt[:500],
        "num_steps": max(1, min(8, int(num_steps))),
    }
    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(url, headers=headers, json=body)
            if resp.status_code != 200:
                return None
            ctype = (resp.headers.get("content-type") or "").lower()
            if "image/" in ctype:
                return resp.content if len(resp.content) > 1024 else None
            data = resp.json()
            img_b64 = (data.get("result") or {}).get("image") or data.get("image")
            if isinstance(img_b64, str) and len(img_b64) > 100:
                raw = base64.b64decode(img_b64)
                return raw if len(raw) > 1024 else None
    except Exception:
        pass
    return None
