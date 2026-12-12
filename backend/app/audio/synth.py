from __future__ import annotations

import io
import wave
from pathlib import Path
import numpy as np


def generate_synthetic_scam_wav(out_path: Path | None = None, duration_sec: float = 3.2, sr: int = 16000) -> bytes:
    """
    Generate a deterministic synthetic-vocoder-like audio clip (low jitter, metallic harmonic
    comb + 6.4 kHz neural-vocoder buzz) representing an AI voice-cloned scam call.
    """
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    # Artificially constant F0 (155 Hz) with robotic syllable envelope
    f0 = 155.0 + 0.3 * np.sin(2 * np.pi * 1.2 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    carrier = (
        0.38 * np.sin(phase)
        + 0.22 * np.sin(2 * phase)
        + 0.14 * np.sin(3 * phase)
        + 0.09 * np.sin(5 * phase)
    )
    # High-frequency vocoder aliasing buzz (6.2 kHz + 7.1 kHz)
    hf_buzz = 0.28 * np.sin(2 * np.pi * 6200 * t) + 0.18 * np.sin(2 * np.pi * 7100 * t)
    # Syllable gating
    envelope = 0.55 + 0.45 * np.clip(np.sin(2 * np.pi * 3.8 * t), 0.0, 1.0)
    rng = np.random.default_rng(77)
    noise = 0.06 * rng.normal(0, 1, size=t.shape)

    sig = (carrier + hf_buzz + noise) * envelope
    sig = np.clip(sig / max(float(np.max(np.abs(sig))), 1e-6) * 0.82, -1.0, 1.0)
    pcm = (sig * 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    raw = buf.getvalue()
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(raw)
    return raw
