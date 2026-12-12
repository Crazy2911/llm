from __future__ import annotations

from app.cognitive.baseline import compute_personal_baseline, score_against_baseline
from app.cognitive.metrics import compute_speech_metrics, synthesize_word_timestamps
from app.graph.seed import MONTH6_STAGE_STORY, SEED_STORIES
from app.schemas import WordTimestamp


def test_deterministic_metrics_exact_pauses():
    words = [
        WordTimestamp(word="Grandmother", start=0.0, end=0.5),
        WordTimestamp(word="baked", start=1.5, end=2.0),  # 1.0s pause > 0.4
        WordTimestamp(word="mango", start=3.0, end=3.5),  # 1.0s pause > 0.4 before noun
        WordTimestamp(word="pickle", start=3.6, end=4.1),  # 0.1s pause
    ]
    m = compute_speech_metrics(words)
    # speaking = 2.0s; pauses > 0.4 = 2.0s => ratio = 1.0
    assert m.pause_to_speech_ratio == 1.0
    assert m.word_count == 4
    assert m.mattr == 1.0
    assert m.mean_pre_noun_latency > 0.4


def test_month6_crosses_acute_cliff_against_personal_baseline():
    baseline_metrics = []
    for item in SEED_STORIES:
        if item["month"] <= 3:
            words = synthesize_word_timestamps(item["transcript"], **item["timing"])
            baseline_metrics.append(compute_speech_metrics(words))

    baseline = compute_personal_baseline(baseline_metrics)
    m6_words = synthesize_word_timestamps(MONTH6_STAGE_STORY["transcript"], **MONTH6_STAGE_STORY["timing"])
    m6_metrics = compute_speech_metrics(m6_words)

    z_scores, z_comp, acute_cliff = score_against_baseline(m6_metrics, baseline)
    assert z_comp > 2.2, f"Expected Month 6 Z_composite > 2.2σ, got {z_comp} ({z_scores})"
    assert acute_cliff is True
