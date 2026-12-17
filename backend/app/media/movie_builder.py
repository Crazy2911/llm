from __future__ import annotations

import asyncio
import hashlib
import math
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np

from app.config import ASSETS_DIR, MEDIA_CACHE_DIR, STORY_THEMES_DIR
from app.providers.local.watercolor_themes import load_theme_watercolor_bytes, select_watercolor_theme

CinemaMode = Literal["hybrid", "multi_clip"]

VIDEO_W = 854
VIDEO_H = 480
VIDEO_FPS = 25
XFADE_SEC = 0.8

SHOWCASE_MP4_THEMES: list[tuple[str, tuple[str, ...]]] = [
    ("mango_pickle.mp4", ("mango", "pickle", "avakai", "monsoon", "courtyard")),
    ("krishna_river.mp4", ("krishna", "river", "boat", "ferry", "water", "bridge")),
    ("diwali_lamps.mp4", ("diwali", "lamp", "diya", "lantern", "festival", "deepavali")),
]


def desired_scene_count(duration_sec: float) -> int:
    """3 scenes for <20s, 4-5 for 20-60s, 6 max for >60s."""
    if duration_sec < 20.0:
        return 3
    if duration_sec <= 40.0:
        return 4
    if duration_sec <= 60.0:
        return 5
    return 6


def _match_tier1_showcase_mp4(title: str, transcript: str) -> Optional[Path]:
    """Tier 1: Check `backend/assets/story_themes/` for pre-rendered showcase .mp4 loops (whole-word match)."""
    if not STORY_THEMES_DIR.exists():
        return None
    hay = f"{title} {transcript}".lower()
    for fname, kws in SHOWCASE_MP4_THEMES:
        candidate = STORY_THEMES_DIR / fname
        if candidate.exists() and candidate.stat().st_size > 4096 and any(re.search(rf"\b{re.escape(k)}\b", hay) for k in kws):
            return candidate
    return None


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
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}): {proc.stderr[-380:]}")


def _format_srt_ts(sec: float) -> str:
    sec = max(0.0, float(sec))
    hrs = int(sec // 3600)
    mins = int((sec % 3600) // 60)
    secs = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms >= 1000:
        secs += 1
        ms = 0
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _write_transcript_srt(transcript: str, total_dur: float, srt_path: Path) -> bool:
    """Build clean, readable timed bottom subtitles synced proportionally to the transcript."""
    cleaned = re.sub(r"\s+", " ", (transcript or "").strip())
    if not cleaned:
        return False
    # Split into natural subtitle chunks (~8-11 words per line)
    words = cleaned.split(" ")
    chunks: list[str] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        if len(cur) >= 9 or (len(cur) >= 5 and w.endswith((".", "!", "?", ","))):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    if not chunks:
        return False

    total_words = max(1, len(words))
    cursor = 0.0
    lines: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        w_cnt = len(ch.split(" "))
        seg_dur = max(1.2, (w_cnt / float(total_words)) * total_dur)
        start = cursor
        end = min(total_dur, cursor + seg_dur)
        if idx == len(chunks):
            end = max(start + 0.8, total_dur)
        cursor = end
        lines.append(f"{idx}\n{_format_srt_ts(start)} --> {_format_srt_ts(end)}\n{ch}\n")
    srt_path.write_text("\n".join(lines), encoding="utf-8")
    return True


def _normalize_video_clip(
    src_mp4: Path,
    dst_mp4: Path,
    target_sec: Optional[float] = None,
    loop_to_fit: bool = False,
) -> None:
    """
    FFmpeg 4.4.2 stability helper: normalizes any clip to exact 854x480, fps=25, setsar=1,
    yuv420p, and video-only stream with uniform timebase so xfade NEVER fails on mismatched SAR/tb.
    """
    vf = (
        f"scale={VIDEO_W}:{VIDEO_H}:force_original_aspect_ratio=increase,"
        f"crop={VIDEO_W}:{VIDEO_H},"
        f"setsar=1,fps={VIDEO_FPS},format=yuv420p"
    )
    cmd = ["ffmpeg", "-y"]
    if loop_to_fit:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-i", str(src_mp4)]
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


def _render_ken_burns_segment(img_path: Path, dst_mp4: Path, duration_sec: float, scene_idx: int) -> None:
    """Render a smooth Ken Burns zoom/pan segment normalized to 854x480, 25fps, SAR=1, yuv420p."""
    frames = max(35, int(round(duration_sec * VIDEO_FPS)))
    if scene_idx % 2 == 0:
        zp = f"zoompan=z='min(zoom+0.0012,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS}"
    else:
        zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS}"

    vf = (
        f"scale={VIDEO_W}:{VIDEO_H}:force_original_aspect_ratio=increase,"
        f"crop={VIDEO_W}:{VIDEO_H},"
        f"{zp},setsar=1,fps={VIDEO_FPS},format=yuv420p"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(img_path),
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
    transcript: str = "",
) -> dict[str, Any]:
    """
    3-Tier Hybrid FFmpeg Storybook Video Pipeline matched 1:1 to Amma's exact recorded audio duration:
      - Tier 1 (Seeded Showcase Themes): Pre-rendered `.mp4` loops in `backend/assets/story_themes/`
        (`mango_pickle.mp4`, `krishna_river.mp4`, `diwali_lamps.mp4`) looped seamlessly to exact audio length.
      - Tier 2 (Live Unseen Stories): Pre-generated FLUX.1-schnell / Stability AI scene images passed via
        `panel_pngs` animated with FFmpeg Ken Burns `zoompan` + 0.8s `xfade` crossfades.
      - Tier 3 (Zero-Fail Offline Fallback): Bundled high-res watercolor PNGs in `backend/assets/story_themes/`
        (`courtyard`, `river`, `jungle`, `space`, `festival`, `night`) animated with Ken Burns `zoompan` + `xfade`.
      - Audio Mix & Subtitles: Mixes `backend/assets/lullaby_bed.mp3` at 12% volume under Amma's voice
        and burns clean bottom subtitles synced to the transcript.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg binary is required for Storybook Cinema movie building")

    movies_dir = MEDIA_CACHE_DIR / "movies"
    movies_dir.mkdir(parents=True, exist_ok=True)

    has_real_audio = bool(audio_path and audio_path.exists())
    audio_sig = f"{audio_path.name}:{audio_path.stat().st_size}" if has_real_audio and audio_path else "lullaby"
    luma_sig = ",".join(p.name for p in (luma_clips or []) if p.exists())
    panels_sig = str(sum(len(b) for b in (panel_pngs or []) if b))
    cache_hash = hashlib.sha256(
        f"v3|{story_id}|{title}|{transcript[:120]}|{'|'.join(captions)}|{mode}|{audio_sig}|{luma_sig}|{panels_sig}".encode()
    ).hexdigest()[:14]
    final_mp4 = movies_dir / f"movie_{story_id}_{cache_hash}.mp4"

    desired_dur = target_duration_sec
    if has_real_audio and audio_path:
        desired_dur = _probe_audio_duration(audio_path, fallback_sec=desired_dur or 6.0)
    desired_dur = max(3.5, float(desired_dur or 7.5))

    if final_mp4.exists() and final_mp4.stat().st_size > 2048:
        return {
            "movie_id": final_mp4.stem,
            "movie_path": final_mp4,
            "movie_url": f"/api/media/movies/{final_mp4.name}",
            "duration_sec": round(desired_dur, 2),
            "mode": mode,
            "tier": "cached",
            "cached": True,
            "has_real_voice": has_real_audio,
            "luma_clips_used": len([p for p in (luma_clips or []) if p.exists()]),
        }

    tier_used = "tier3_watercolor_ken_burns"

    with tempfile.TemporaryDirectory(prefix="kutumbos_cinema_") as tmp:
        tmp_dir = Path(tmp)
        segment_paths: list[Path] = []
        segment_durs: list[float] = []

        valid_luma = [p for p in (luma_clips or []) if p.exists() and p.stat().st_size > 1024]
        tier1_mp4 = _match_tier1_showcase_mp4(title, transcript) if not valid_luma else None

        if tier1_mp4 is not None and not (panel_pngs and len(panel_pngs) >= 3):
            # Tier 1: Smoothly loop pre-rendered showcase theme MP4 to exact 1:1 voice duration
            tier_used = f"tier1_showcase_loop:{tier1_mp4.name}"
            looped_p = tmp_dir / "tier1_loop.mp4"
            _normalize_video_clip(tier1_mp4, looped_p, target_sec=desired_dur, loop_to_fit=True)
            segment_paths.append(looped_p)
            segment_durs.append(desired_dur)
        elif mode == "multi_clip" and len(valid_luma) >= 2:
            tier_used = "luma_multi_clip"
            for idx, lpath in enumerate(valid_luma[:3]):
                norm_p = tmp_dir / f"seg_{idx}.mp4"
                clip_d = _probe_audio_duration(lpath, fallback_sec=5.0)
                _normalize_video_clip(lpath, norm_p, target_sec=clip_d)
                segment_paths.append(norm_p)
                segment_durs.append(clip_d)
        else:
            # Tier 2 (Cloudflare FLUX / Stability AI images) or Tier 3 (Bundled Watercolor PNG themes)
            remaining = desired_dur
            if valid_luma:
                intro_d = min(5.0, max(2.5, desired_dur * 0.45))
                norm_intro = tmp_dir / "seg_intro.mp4"
                _normalize_video_clip(valid_luma[0], norm_intro, target_sec=intro_d)
                segment_paths.append(norm_intro)
                segment_durs.append(intro_d)
                remaining = max(3.0, desired_dur - intro_d + XFADE_SEC)

            n_scenes = desired_scene_count(desired_dur)
            scene_caps = list(captions or [title])[:n_scenes]
            while len(scene_caps) < n_scenes:
                scene_caps.append(title)

            has_custom_panels = bool(panel_pngs and any(p and len(p) > 2048 for p in panel_pngs))
            tier_used = "tier2_flux_ai_scenes" if has_custom_panels else "tier3_watercolor_themes"

            total_xfades = max(0, (len(segment_paths) + n_scenes) - 1)
            seg_d = max(2.0, (remaining + total_xfades * XFADE_SEC) / float(n_scenes))

            for idx, cap in enumerate(scene_caps):
                img_p = tmp_dir / f"scene_{idx}.png"
                if panel_pngs and idx < len(panel_pngs) and panel_pngs[idx] and len(panel_pngs[idx]) > 1024:
                    img_p.write_bytes(panel_pngs[idx])
                else:
                    theme = select_watercolor_theme(f"{title} {cap} {transcript}", scene_index=idx)
                    img_p.write_bytes(load_theme_watercolor_bytes(theme, scene_index=idx))
                seg_p = tmp_dir / f"seg_kb_{idx}.mp4"
                _render_ken_burns_segment(img_p, seg_p, duration_sec=seg_d, scene_idx=idx)
                segment_paths.append(seg_p)
                segment_durs.append(seg_d)

        # Stitch normalized segments with 0.8s xfade crossfades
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
                    "-t",
                    f"{desired_dur:.2f}",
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

        # Burn in clean, readable bottom subtitles synced to the transcript (if present)
        video_for_mux = stitched_video
        srt_path = tmp_dir / "story.srt"
        if _write_transcript_srt(transcript, desired_dur, srt_path):
            subbed_video = tmp_dir / "stitched_sub.mp4"
            escaped_srt = str(srt_path).replace("\\", "/").replace(":", "\\:")
            style = (
                "FontName=DejaVu Sans,FontSize=17,PrimaryColour=&H00FFFFFF,"
                "OutlineColour=&H00121826,BackColour=&H99090D16,BorderStyle=4,"
                "Outline=1,Shadow=0,Alignment=2,MarginV=22"
            )
            try:
                _run_ffmpeg(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(stitched_video),
                        "-vf",
                        f"subtitles='{escaped_srt}':force_style='{style}'",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "ultrafast",
                        "-pix_fmt",
                        "yuv420p",
                        "-an",
                        str(subbed_video),
                    ]
                )
                if subbed_video.exists() and subbed_video.stat().st_size > 2048:
                    video_for_mux = subbed_video
            except Exception:
                video_for_mux = stitched_video

        # Audio: Mix `backend/assets/lullaby_bed.mp3` at 12% volume under Amma's real voice
        lullaby_bed = ASSETS_DIR / "lullaby_bed.mp3"
        if has_real_audio and audio_path:
            if lullaby_bed.exists() and lullaby_bed.stat().st_size > 1024:
                mux_cmd = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(video_for_mux),
                    "-i",
                    str(audio_path),
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(lullaby_bed),
                    "-filter_complex",
                    "[1:a]volume=1.0[voice];[2:a]volume=0.12[bed];[voice][bed]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                    "-map",
                    "0:v:0",
                    "-map",
                    "[aout]",
                    "-t",
                    f"{desired_dur:.2f}",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-movflags",
                    "+faststart",
                    str(final_mp4),
                ]
            else:
                mux_cmd = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(video_for_mux),
                    "-i",
                    str(audio_path),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-t",
                    f"{desired_dur:.2f}",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-movflags",
                    "+faststart",
                    str(final_mp4),
                ]
        else:
            fallback_audio = (
                lullaby_bed
                if (lullaby_bed.exists() and lullaby_bed.stat().st_size > 1024)
                else _make_gentle_lullaby_wav(desired_dur, tmp_dir / "lullaby.wav")
            )
            mux_cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(video_for_mux),
                "-stream_loop",
                "-1",
                "-i",
                str(fallback_audio),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-t",
                f"{desired_dur:.2f}",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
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
        "tier": tier_used,
        "cached": False,
        "has_real_voice": has_real_audio,
        "luma_clips_used": len([p for p in (luma_clips or []) if p.exists()]),
    }


async def build_storybook_movie(**kwargs: Any) -> dict[str, Any]:
    return await asyncio.to_thread(build_storybook_movie_sync, **kwargs)
