from __future__ import annotations

import io
import wave
from typing import Any, Callable, Optional

import numpy as np
from scipy.fft import rfft, rfftfreq


def _load_wav_mono(audio_bytes: bytes) -> tuple[np.ndarray, int]:
    """Decode any browser audio (WebM/Opus/MP3/OGG/WAV) via FFmpeg to 16 kHz mono WAV float32 in [-1, 1]."""
    from app.clients.cloudflare_ai import decode_audio_to_wav_16k_mono

    wav_bytes = audio_bytes
    if not audio_bytes[:4] == b"RIFF":
        decoded = decode_audio_to_wav_16k_mono(audio_bytes, "mic.webm")
        if decoded:
            wav_bytes = decoded
    else:
        # Still normalize stereo/unusual sample-rate WAV cleanly when ffmpeg exists
        decoded = decode_audio_to_wav_16k_mono(audio_bytes, "mic.wav")
        if decoded:
            wav_bytes = decoded

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sampwidth == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    if n_channels > 1:
        data = data.reshape(-1, n_channels).mean(axis=1)
    return data, sr


def extract_acoustic_features(audio_bytes: bytes) -> dict[str, float]:
    """
    Compute interpretable acoustic spoofing cues:
      - spectral_flatness: high flatness or abnormally smooth vocoder harmonic floor
      - mfcc_delta_variance: low micro-variation in neural TTS compared to natural speech
      - pitch_jitter_pct: abnormally low/regular F0 jitter in synthetic voice clones
      - hf_artifact_ratio: high-frequency (>6.5 kHz) vocoder buzz / aliasing energy ratio
    """
    try:
        samples, sr = _load_wav_mono(audio_bytes)
    except Exception:
        # Fallback if non-WAV (e.g. WebM from browser MediaRecorder): inspect raw byte entropy
        arr = np.frombuffer(audio_bytes[:32768], dtype=np.uint8).astype(np.float32)
        if arr.size < 256:
            return {
                "spectral_flatness": 0.18,
                "mfcc_delta_variance": 0.42,
                "pitch_jitter_pct": 1.6,
                "hf_artifact_ratio": 0.08,
            }
        samples = (arr - 128.0) / 128.0
        sr = 16000

    if samples.size < 512:
        return {
            "spectral_flatness": 0.15,
            "mfcc_delta_variance": 0.5,
            "pitch_jitter_pct": 1.8,
            "hf_artifact_ratio": 0.05,
        }

    # Frame signal (25ms window, 10ms hop)
    win = max(256, int(0.025 * sr))
    hop = max(128, int(0.010 * sr))
    n_frames = max(1, (len(samples) - win) // hop)
    n_frames = min(n_frames, 250)

    hann = np.hanning(win)
    freqs = rfftfreq(win, 1.0 / sr)

    flatness_list = []
    hf_ratios = []
    log_band_energies = []
    f0_estimates = []

    for i in range(n_frames):
        frame = samples[i * hop : i * hop + win]
        if len(frame) < win:
            break
        energy = float(np.mean(frame**2))
        if energy < 1e-5:
            continue
        spec = np.abs(rfft(frame * hann)) + 1e-9
        power = spec**2

        # Geometric / arithmetic mean = spectral flatness
        geo_mean = float(np.exp(np.mean(np.log(power))))
        arith_mean = float(np.mean(power))
        flatness_list.append(geo_mean / max(arith_mean, 1e-12))

        # High-frequency vocoder artifact ratio (> 5.5 kHz)
        hf_mask = freqs >= min(5500.0, sr * 0.34)
        hf_ratios.append(float(power[hf_mask].sum() / max(power.sum(), 1e-12)))

        # 12 log-mel-like filterbank bands (MFCC proxy)
        bands = np.array_split(power, 12)
        log_band_energies.append([float(np.log(b.mean() + 1e-9)) for b in bands])

        # Autocorrelation F0 estimate (70 Hz – 350 Hz)
        ac = np.correlate(frame, frame, mode="full")[win - 1 :]
        min_lag = max(1, int(sr / 350))
        max_lag = min(win - 1, int(sr / 70))
        if max_lag > min_lag:
            peak_lag = min_lag + int(np.argmax(ac[min_lag:max_lag]))
            f0_estimates.append(sr / peak_lag)

    spectral_flatness = float(np.mean(flatness_list)) if flatness_list else 0.12
    hf_artifact_ratio = float(np.mean(hf_ratios)) if hf_ratios else 0.05

    if len(log_band_energies) >= 3:
        mat = np.array(log_band_energies)
        deltas = np.diff(mat, axis=0)
        mfcc_delta_var = float(np.mean(np.var(deltas, axis=0)))
    else:
        mfcc_delta_var = 0.45

    if len(f0_estimates) >= 4:
        f0_arr = np.array(f0_estimates)
        jitter = float(np.mean(np.abs(np.diff(f0_arr))) / max(float(np.mean(f0_arr)), 1.0)) * 100.0
    else:
        jitter = 1.8

    # Additional prosodic urgency cues (inspired by Fraud-Call-Detection-main)
    rms_all = np.sqrt(np.mean(samples**2)) + 1e-9
    energy_peak = float(np.max(np.abs(samples)))
    voiced_ratio = round(len(flatness_list) / max(1, n_frames), 4)
    spectral_flux = (
        round(float(np.mean(np.linalg.norm(np.diff(np.array(log_band_energies), axis=0), axis=1))), 4)
        if len(log_band_energies) >= 2
        else 0.0
    )

    return {
        "spectral_flatness": round(spectral_flatness, 4),
        "mfcc_delta_variance": round(mfcc_delta_var, 4),
        "pitch_jitter_pct": round(jitter, 3),
        "hf_artifact_ratio": round(hf_artifact_ratio, 4),
        "energy_peak": round(energy_peak, 4),
        "energy_rms": round(float(rms_all), 4),
        "voiced_ratio": voiced_ratio,
        "spectral_flux": spectral_flux,
    }


def score_acoustic_spoof(
    audio_bytes: bytes,
    cnn_hook: Optional[Callable[[bytes], float]] = None,
) -> tuple[float, dict[str, float]]:
    """
    Returns (synthetic_voice_probability 0..100, feature_dict).
    Structured with an optional `cnn_hook` to plug directly into an ASVspoof-trained CNN.
    """
    features = extract_acoustic_features(audio_bytes)
    if cnn_hook is not None:
        prob = float(np.clip(cnn_hook(audio_bytes), 0.0, 100.0))
        return round(prob, 1), features

    # Recalibrated logistic scoring so natural live human microphone speech scores Low (<25%),
    # while synthetic neural/buzz vocoders (high HF buzz + ultra-low pitch jitter + flat floor) score >75%.
    hf_score = np.clip((features["hf_artifact_ratio"] - 0.14) / 0.22, 0.0, 1.0)
    jitter_score = np.clip((0.95 - features["pitch_jitter_pct"]) / 0.85, 0.0, 1.0)
    flat_score = np.clip((features["spectral_flatness"] - 0.16) / 0.28, 0.0, 1.0)
    delta_score = np.clip((0.35 - features["mfcc_delta_variance"]) / 0.30, 0.0, 1.0)

    logit = -2.35 + 2.7 * hf_score + 2.2 * jitter_score + 1.8 * flat_score + 1.3 * delta_score
    prob = float(100.0 / (1.0 + np.exp(-logit)))
    return round(prob, 1), features
