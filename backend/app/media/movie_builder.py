from __future__ import annotations

import asyncio
import hashlib
import io
import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.config import MEDIA_CACHE_DIR, STATE_DIR

CinemaMode = Literal["hybrid", "multi_clip"]

VIDEO_W = 854
VIDEO_H = 480
VIDEO_FPS = 25
XFADE_SEC = 0.8


def _render_watercolor_scene_png(
    title: str,
    caption: str,
    scene_index: int,
    width: int = VIDEO_W,
    height: int = VIDEO_H,
) -> bytes:
    """
    Generate a rich warm watercolor-style 854x480 PNG storybook keyframe via Pillow
    (used both as Stability AI fallback and as deterministic Ken Burns scenes).
    """
    txt_low = f"{title} {caption}".lower()
    if any(k in txt_low for k in ("river", "boat", "krishna", "water", "ferry", "bridge")):
        theme = "river"
    elif any(k in txt_low for k in ("mango", "pickle", "monsoon", "rain", "tree", "courtyard")):
        theme = "mango"
    else:
        theme = "lamps"

    img = Image.new("RGB", (width, height))
    px = img.load()

    palettes = {
        "river": ((22, 54, 92), (82, 148, 198), (247, 208, 128)),
        "mango": ((42, 86, 62), (124, 178, 118), (245, 194, 92)),
        "lamps": ((34, 38, 78), (98, 72, 128), (248, 188, 92)),
    }
    top_c, mid_c, warm_c = palettes[theme]

    # Soft painterly vertical sky gradient
    for y in range(height):
        t = y / float(height - 1)
        if t < 0.65:
            u = t / 0.65
            r = int(top_c[0] * (1 - u) + mid_c[0] * u)
            g = int(top_c[1] * (1 - u) + mid_c[1] * u)
            b = int(top_c[2] * (1 - u) + mid_c[2] * u)
        else:
            u = (t - 0.65) / 0.35
            r = int(mid_c[0] * (1 - u) + warm_c[0] * 0.45 * u)
            g = int(mid_c[1] * (1 - u) + warm_c[1] * 0.45 * u)
            b = int(mid_c[2] * (1 - u) + warm_c[2] * 0.45 * u)
        for x in range(width):
            px[x, y] = (r, g, b)

    draw = ImageDraw.Draw(img, "RGBA")
    shift = (scene_index - 1) * 42

    # Warm glowing moon / sun
    cx, cy = 680 - shift, 105 + (scene_index % 2) * 18
    for rad, alpha in ((78, 35), (54, 65), (36, 225)):
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(254, 240, 178, alpha))

    # Stars / fireflies
    rng = np.random.default_rng(100 + scene_index * 31)
    for _ in range(28):
        sx = int(rng.integers(24, width - 24))
        sy = int(rng.integers(20, int(height * 0.52)))
        sr = int(rng.integers(2, 4))
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 248, 220, 190))

    if theme == "river":
        draw.rectangle([0, 300, width, height], fill=(18, 86, 128, 240))
        for ry in range(315, height, 22):
            draw.line([(40, ry), (width - 40, ry)], fill=(154, 215, 245, 70), width=2)
        bx = 290 + shift
        draw.polygon([(bx, 310), (bx + 240, 310), (bx + 205, 348), (bx + 35, 348)], fill=(120, 62, 26, 255))
        draw.line([(bx + 120, 310), (bx + 120, 185)], fill=(254, 243, 199, 255), width=5)
        draw.polygon([(bx + 124, 190), (bx + 215, 286), (bx + 124, 294)], fill=(253, 230, 138, 235))
        # Floating golden river lanterns
        for lx in (160, 480, 660):
            draw.ellipse([lx - 14, 342, lx + 14, 362], fill=(245, 158, 11, 140))
            draw.ellipse([lx - 6, 346, lx + 6, 358], fill=(254, 249, 195, 255))
    elif theme == "mango":
        draw.rectangle([0, 345, width, height], fill=(56, 98, 42, 255))
        tx = 560 - shift
        draw.rounded_rectangle([tx, 210, tx + 44, 370], radius=10, fill=(104, 60, 24, 255))
        draw.ellipse([tx - 95, 115, tx + 135, 295], fill=(34, 108, 56, 245))
        for mx, my in ((tx - 45, 195), (tx + 35, 175), (tx + 70, 225), (tx - 5, 238)):
            draw.ellipse([mx, my, mx + 22, my + 30], fill=(251, 191, 36, 255))
        # Courtyard pickle jar
        draw.rounded_rectangle([185 + shift, 285, 255 + shift, 365], radius=14, fill=(180, 83, 9, 255))
        draw.rounded_rectangle([177 + shift, 274, 263 + shift, 292], radius=6, fill=(254, 243, 199, 255))
    else:
        draw.rectangle([0, 330, width, height], fill=(42, 46, 72, 255))
        for lx in (210, 425, 640):
            x0 = lx + (shift // 3)
            draw.ellipse([x0 - 46, 255, x0 + 46, 345], fill=(245, 158, 11, 55))
            draw.chord([x0 - 38, 295, x0 + 38, 345], start=0, end=180, fill=(180, 83, 9, 255))
            draw.polygon([(x0, 265), (x0 + 14, 306), (x0, 318), (x0 - 14, 306)], fill=(253, 224, 71, 255))

    # Warm translucent bottom storybook banner
    draw.rounded_rectangle([26, height - 92, width - 26, height - 20], radius=16, fill=(18, 24, 38, 188))
    font = ImageFont.load_default()
    draw.text((44, height - 78), f"SCENE {scene_index}  •  {title[:48]}", fill=(253, 224, 71, 255), font=font)
    draw.text((44, height - 54), caption[:96], fill=(248, 250, 252, 255), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_gentle_lullaby_wav(duration_sec: float, out_path: Path) -> Path:
    """Create a soft warm lullaby chime WAV track when no recorded voice file is supplied."""
    sr = 22050
    dur = max(4.0, float(duration_sec))
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    notes = [261.63, 329.63, 392.0, 329.63, 293.66, 349.23, 392.0, 261.63]
    sig = np.zeros_like(t)
    seg_len = dur / len(notes)
    for i, freq in enumerate(notes):
        mask = (t >= i * seg_len) & (t < (i + 1) * seg_len)
        lt = t[mask] - i * seg_len
        env = np.sin(np.pi * lt / max(seg_len, 0.1)) ** 0.6 * np.exp(-0.35 * lt)
        sig[mask] = (0.18 * np.sin(2 * np.pi * freq * lt) + 0.06 * np.sin(2 * np.pi * freq * 2 * lt)) * env
    pcm = np.clip(sig * 32767, -32767, 32767).astype(np.int16)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_path


def _probe_audio_duration(audio_path: Path, fallback_sec: float = 8.0) -> float:
    if not audio_path.exists():
        return fallback_sec
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            out = subprocess.check_output(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=6,
            ).strip()
            val = float(out)
            if math.isfinite(val) and val > 0.5:
                return round(val, 2)
        except Exception:
            pass
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                if wf.getframerate() > 0:
                    return round(wf.getnframes() / float(wf.getframerate()), 2)
        except Exception:
            pass
    return fallback_sec


def _run_ffmpeg(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=90)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}): {proc.stderr[-380:]}")


def _normalize_video_clip(src_mp4: Path, dst_mp4: Path, target_sec: Optional[float] = None) -> None:
    """
    FFmpeg 4.4.2 stability helper: normalizes any clip to exact 854x480, fps=25, setsar=1,
    yuv420p, and video-only stream with uniform timebase so xfade NEVER fails on mismatched SAR/tb.
    """
    vf = (
        f"scale={VIDEO_W}:{VIDEO_H}:force_original_aspect_ratio=decrease,"
        f"pad={VIDEO_W}:{VIDEO_H}:(ow-iw)/2:(oh-ih)/2,"
        f"setsar=1,fps={VIDEO_FPS},format=yuv420p"
    )
    cmd = ["ffmpeg", "-y", "-i", str(src_mp4)]
    if target_sec is not None:
        cmd += ["-t", f"{target_sec:.2f}"]
    cmd += [
        "-vf",
        vf,
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        "25000",
        str(dst_mp4),
    ]
    _run_ffmpeg(cmd)


def _render_ken_burns_segment(png_path: Path, dst_mp4: Path, duration_sec: float, scene_idx: int) -> None:
    """Render a smooth Ken Burns zoom/pan segment normalized to 854x480, 25fps, SAR=1, yuv420p."""
    frames = max(35, int(round(duration_sec * VIDEO_FPS)))
    # Alternate gentle zoom-in and pan directions per scene
    if scene_idx % 2 == 0:
        zp = f"zoompan=z='min(zoom+0.0012,1.14)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS}"
    else:
        zp = f"zoompan=z='1.08':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS}"

    vf = (
        f"scale={VIDEO_W}:{VIDEO_H}:force_original_aspect_ratio=decrease,"
        f"pad={VIDEO_W}:{VIDEO_H}:(ow-iw)/2:(oh-ih)/2,"
        f"{zp},setsar=1,fps={VIDEO_FPS},format=yuv420p"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(png_path),
        "-t",
        f"{duration_sec:.2f}",
        "-vf",
        vf,
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        "25000",
        str(dst_mp4),
    ]
    _run_ffmpeg(cmd)


def build_storybook_movie_sync(
    story_id: str,
    title: str,
    captions: list[str],
    audio_path: Optional[Path] = None,
    luma_clips: Optional[list[Path]] = None,
    panel_pngs: Optional[list[bytes]] = None,
    mode: CinemaMode = "hybrid",
    target_duration_sec: Optional[float] = None,
) -> dict[str, Any]:
    """
    Build a full-length playable .mp4 bedtime movie matched to Grandma's exact recorded audio duration:
      - Normalizes EVERY segment to 854x480, fps=25, setsar=1, format=yuv420p (FFmpeg 4.4.2 safe)
      - Applies 0.8s xfade crossfades between scenes
      - Muxes Grandma's real recorded audio (.webm/.wav/.mp3) or soft fallback lullaby into AAC MP4
      - Caches under `backend/.state/media/movies/{cache_key}.mp4`
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg binary is required for Storybook Cinema movie building")

    movies_dir = MEDIA_CACHE_DIR / "movies"
    movies_dir.mkdir(parents=True, exist_ok=True)

    has_real_audio = bool(audio_path and audio_path.exists())
    audio_sig = f"{audio_path.name}:{audio_path.stat().st_size}" if has_real_audio and audio_path else "lullaby"
    luma_sig = ",".join(p.name for p in (luma_clips or []) if p.exists())
    cache_hash = hashlib.sha256(
        f"{story_id}|{title}|{'|'.join(captions)}|{mode}|{audio_sig}|{luma_sig}".encode()
    ).hexdigest()[:14]
    final_mp4 = movies_dir / f"movie_{story_id}_{cache_hash}.mp4"

    desired_dur = target_duration_sec
    if has_real_audio and audio_path:
        desired_dur = _probe_audio_duration(audio_path, fallback_sec=desired_dur or 6.0)
    desired_dur = max(4.5, float(desired_dur or 7.5))

    if final_mp4.exists() and final_mp4.stat().st_size > 2048:
        return {
            "movie_id": final_mp4.stem,
            "movie_path": final_mp4,
            "movie_url": f"/api/media/movies/{final_mp4.name}",
            "duration_sec": round(desired_dur, 2),
            "mode": mode,
            "cached": True,
            "has_real_voice": has_real_audio,
            "luma_clips_used": len([p for p in (luma_clips or []) if p.exists()]),
        }

    with tempfile.TemporaryDirectory(prefix="kutumbos_cinema_") as tmp:
        tmp_dir = Path(tmp)
        segment_paths: list[Path] = []
        segment_durs: list[float] = []

        valid_luma = [p for p in (luma_clips or []) if p.exists() and p.stat().st_size > 1024]

        if mode == "multi_clip" and len(valid_luma) >= 2:
            # Chain Luma Ray2 clips directly (normalized for FFmpeg 4.4 xfade)
            for idx, lpath in enumerate(valid_luma[:3]):
                norm_p = tmp_dir / f"seg_{idx}.mp4"
                clip_d = _probe_audio_duration(lpath, fallback_sec=5.0)
                _normalize_video_clip(lpath, norm_p, target_sec=clip_d)
                segment_paths.append(norm_p)
                segment_durs.append(clip_d)
        else:
            # Hybrid Cinema Mode: optional Luma Ray2 intro + 3 Ken Burns watercolor scenes scaled to audio duration
            remaining = desired_dur
            if valid_luma:
                intro_d = min(5.0, max(2.5, desired_dur * 0.45))
                norm_intro = tmp_dir / "seg_intro.mp4"
                _normalize_video_clip(valid_luma[0], norm_intro, target_sec=intro_d)
                segment_paths.append(norm_intro)
                segment_durs.append(intro_d)
                remaining = max(3.5, desired_dur - intro_d + XFADE_SEC)

            scene_caps = (captions or [title])[:3]
            while len(scene_caps) < 3:
                scene_caps.append(title)

            # Account for 0.8s overlap per crossfade so final length matches Grandma's voice duration
            n_kb = len(scene_caps)
            total_xfades = (len(segment_paths) + n_kb) - 1
            seg_d = max(2.2, (remaining + total_xfades * XFADE_SEC) / float(n_kb))

            for idx, cap in enumerate(scene_caps):
                png_p = tmp_dir / f"scene_{idx}.png"
                if panel_pngs and idx < len(panel_pngs) and panel_pngs[idx]:
                    png_p.write_bytes(panel_pngs[idx])
                else:
                    png_p.write_bytes(_render_watercolor_scene_png(title, cap, idx + 1))
                seg_p = tmp_dir / f"seg_kb_{idx}.mp4"
                _render_ken_burns_segment(png_p, seg_p, duration_sec=seg_d, scene_idx=idx)
                segment_paths.append(seg_p)
                segment_durs.append(seg_d)

        # Stitch normalized segments with 0.8s xfade crossfades (FFmpeg 4.4 safe timebase & SAR)
        stitched_video = tmp_dir / "stitched.mp4"
        if len(segment_paths) == 1:
            shutil.copyfile(segment_paths[0], stitched_video)
        else:
            inputs: list[str] = []
            for p in segment_paths:
                inputs += ["-i", str(p)]

            filter_parts: list[str] = []
            for idx in range(len(segment_paths)):
                filter_parts.append(
                    f"[{idx}:v]fps={VIDEO_FPS},setsar=1,settb=1/25000,format=yuv420p[v{idx}]"
                )

            cur_label = "v0"
            cur_dur = segment_durs[0]
            for idx in range(1, len(segment_paths)):
                fade = min(XFADE_SEC, max(0.3, min(cur_dur, segment_durs[idx]) * 0.35))
                offset = max(0.1, cur_dur - fade)
                out_label = f"xf{idx}"
                filter_parts.append(
                    f"[{cur_label}][v{idx}]xfade=transition=fade:duration={fade:.2f}:offset={offset:.2f}[{out_label}]"
                )
                cur_label = out_label
                cur_dur = offset + segment_durs[idx]

            filter_complex = ";".join(filter_parts)
            cmd = (
                ["ffmpeg", "-y"]
                + inputs
                + [
                    "-filter_complex",
                    filter_complex,
                    "-map",
                    f"[{cur_label}]",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(stitched_video),
                ]
            )
            _run_ffmpeg(cmd)

        # Mux Grandma's real voice audio (or gentle fallback lullaby) into final .mp4
        if has_real_audio and audio_path:
            mux_audio = audio_path
        else:
            mux_audio = _make_gentle_lullaby_wav(desired_dur, tmp_dir / "lullaby.wav")

        mux_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(stitched_video),
            "-i",
            str(mux_audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ]
        _run_ffmpeg(mux_cmd)

    actual_dur = _probe_audio_duration(final_mp4, fallback_sec=desired_dur)
    return {
        "movie_id": final_mp4.stem,
        "movie_path": final_mp4,
        "movie_url": f"/api/media/movies/{final_mp4.name}",
        "duration_sec": round(actual_dur, 2),
        "mode": mode,
        "cached": False,
        "has_real_voice": has_real_audio,
        "luma_clips_used": len([p for p in (luma_clips or []) if p.exists()]),
    }


async def build_storybook_movie(**kwargs: Any) -> dict[str, Any]:
    return await asyncio.to_thread(build_storybook_movie_sync, **kwargs)
