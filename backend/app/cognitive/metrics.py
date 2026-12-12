from __future__ import annotations

import re
from typing import Sequence

import numpy as np

from app.schemas import SpeechMetrics, WordTimestamp

PRONOUNS_AND_VAGUE = {
    "it", "its", "that", "this", "these", "those", "thing", "things", "stuff",
    "he", "him", "his", "she", "her", "hers", "they", "them", "their",
    "something", "someone", "somebody", "somewhere", "whatsit", "whatchamacallit",
    "there", "here", "one", "ones",
}

HESITATIONS = {"um", "uh", "er", "erm", "hmm", "ah", "wait", "well"}

STOPWORDS = PRONOUNS_AND_VAGUE | HESITATIONS | {
    "a", "an", "the", "and", "or", "but", "if", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "up", "about", "into", "over", "after", "before",
    "is", "am", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "would", "could", "should", "may", "might", "can",
    "not", "no", "yes", "so", "very", "just", "then", "now", "when", "where", "why",
    "how", "all", "each", "every", "both", "few", "more", "most", "other", "some",
    "such", "only", "own", "same", "than", "too", "also", "again", "still", "even",
    "i", "me", "my", "we", "us", "our", "you", "your", "oh", "like", "know",
    "went", "go", "going", "came", "come", "said", "say", "tell", "told", "saw",
    "see", "made", "make", "took", "take", "gave", "give", "used", "put", "got",
    "remember", "forgot", "forget", "called", "wanted", "liked", "loved", "kept",
    "always", "never", "really", "little", "big", "warm", "sweet", "bright", "old",
    "new", "good", "great", "long", "early", "late", "soft", "fresh", "small",
    "red", "yellow", "green", "blue", "gold", "golden", "tall", "cool", "hot",
    "around", "across", "near", "down", "out", "off", "back", "away", "together",
}

KNOWN_CONTENT_NOUNS = {
    "mango", "mangoes", "pickle", "jar", "jars", "courtyard", "terrace", "summer",
    "monsoon", "rain", "clouds", "veranda", "spice", "mustard", "oil", "chili",
    "salt", "kitchen", "grandmother", "amma", "father", "mother", "river", "krishna",
    "boat", "ferry", "water", "bridge", "vijayawada", "kanuru", "temple", "bells",
    "lamps", "diwali", "diyas", "clay", "wick", "cotton", "sweets", "laddu", "jaggery",
    "coconut", "jasmine", "flowers", "garland", "train", "station", "ticket", "school",
    "chalk", "slate", "banyan", "tree", "birds", "sparrows", "cricket", "radio",
    "song", "story", "aarav", "rahul", "ravi", "lakshmi", "ramesh", "savitri",
    "doctor", "medicine", "tablet", "glass", "tea", "coffee", "milk", "rice",
    "curd", "garden", "neem", "leaves", "festival", "sari", "silk", "bangles",
    "evening", "morning", "night", "stars", "moon", "wind", "breeze", "fishermen",
    "lantern", "lanterns", "market", "bazaar", "basket", "pepper", "turmeric",
    "tamarind", "pond", "lotus", "peacock", "bicycle", "umbrella", "books",
}


def _clean_token(word: str) -> str:
    return re.sub(r"[^a-zA-Z0-9']", "", word).lower()


def _is_content_noun(token: str) -> bool:
    if not token or len(token) < 3:
        return False
    if token in KNOWN_CONTENT_NOUNS:
        return True
    if token in STOPWORDS:
        return False
    if token.endswith(("ing", "ed", "ly")):
        return False
    return True


def compute_mattr(tokens: list[str], window: int = 25) -> float:
    """Moving-Average Type-Token Ratio (Covington & McFall, 2010)."""
    clean = [t for t in tokens if t and t not in HESITATIONS]
    n = len(clean)
    if n == 0:
        return 0.0
    if n <= window:
        return round(len(set(clean)) / n, 4)
    ratios = []
    for i in range(n - window + 1):
        seg = clean[i : i + window]
        ratios.append(len(set(seg)) / window)
    return round(float(np.mean(ratios)), 4)


def compute_rqa_recurrence_rate(tokens: list[str]) -> float:
    """
    Symbolic Recurrence Quantification Analysis (Penn State RQA 2025 inspired):
    Measures lexical/symbolic self-repetition + hesitation recurrence density.
    """
    clean = [t for t in tokens if t]
    n = len(clean)
    if n < 3:
        return 0.0

    # Content + hesitation symbolic sequence (drop ultra-common function articles)
    filtered = [
        t for t in clean
        if t not in {"the", "a", "an", "and", "to", "of", "in", "on", "at", "for", "with"}
    ]
    m = len(filtered)
    if m < 3:
        return 0.0

    arr = np.array(filtered)
    # Recurrence matrix R[i, j] = 1 if token[i] == token[j] and i != j
    eq = arr[:, None] == arr[None, :]
    np.fill_diagonal(eq, False)
    base_rr = float(eq.sum()) / float(m * (m - 1))

    # Diagonal line density (determinism proxy: consecutive repeated 2-grams)
    diag_hits = 0
    for i in range(m - 1):
        for j in range(i + 1, m - 1):
            if filtered[i] == filtered[j] and filtered[i + 1] == filtered[j + 1]:
                diag_hits += 1
    bigram_rr = diag_hits / max(1.0, (m * (m - 1)) / 2.0)

    # Hesitation density
    hes_rate = sum(1 for t in clean if t in HESITATIONS) / float(n)

    combined = base_rr + 1.8 * bigram_rr + 0.6 * hes_rate
    return round(float(combined), 4)


def compute_speech_metrics(
    words: Sequence[WordTimestamp],
    pause_threshold_sec: float = 0.4,
) -> SpeechMetrics:
    """
    Deterministic acoustic + linguistic biomarker computation from word-level timestamps.
    NEVER calls an LLM.
    """
    if not words:
        return SpeechMetrics(
            pause_to_speech_ratio=0.0,
            mean_pre_noun_latency=0.0,
            mattr=0.0,
            pronoun_to_noun_ratio=0.0,
            rqa_recurrence_rate=0.0,
            speaking_duration_sec=0.0,
            total_duration_sec=0.0,
            word_count=0,
        )

    tokens = [_clean_token(w.word) for w in words]
    speaking_dur = sum(max(0.05, float(w.end) - float(w.start)) for w in words)
    total_dur = max(speaking_dur, float(words[-1].end) - float(words[0].start))

    pauses_over_thresh = 0.0
    pre_noun_latencies: list[float] = []

    for i in range(1, len(words)):
        gap = max(0.0, float(words[i].start) - float(words[i - 1].end))
        if gap > pause_threshold_sec:
            pauses_over_thresh += gap
        if _is_content_noun(tokens[i]):
            pre_noun_latencies.append(gap)

    pause_to_speech_ratio = pauses_over_thresh / max(speaking_dur, 0.5)
    mean_pre_noun_latency = (
        float(np.mean(pre_noun_latencies)) if pre_noun_latencies else 0.0
    )

    mattr = compute_mattr(tokens)

    pronoun_count = sum(1 for t in tokens if t in PRONOUNS_AND_VAGUE)
    noun_count = sum(1 for t in tokens if _is_content_noun(t))
    pronoun_to_noun_ratio = pronoun_count / max(noun_count, 1)

    rqa_rr = compute_rqa_recurrence_rate(tokens)

    return SpeechMetrics(
        pause_to_speech_ratio=round(pause_to_speech_ratio, 4),
        mean_pre_noun_latency=round(mean_pre_noun_latency, 4),
        mattr=round(mattr, 4),
        pronoun_to_noun_ratio=round(pronoun_to_noun_ratio, 4),
        rqa_recurrence_rate=round(rqa_rr, 4),
        speaking_duration_sec=round(speaking_dur, 2),
        total_duration_sec=round(total_dur, 2),
        word_count=len(words),
    )


def synthesize_word_timestamps(
    transcript: str,
    avg_word_sec: float = 0.34,
    base_gap_sec: float = 0.08,
    pre_noun_pause_sec: float = 0.14,
    long_pause_prob: float = 0.05,
    long_pause_sec: float = 0.75,
    seed: int = 42,
) -> list[WordTimestamp]:
    """Deterministically generate realistic word-level timestamps for transcripts without ASR timings."""
    rng = np.random.default_rng(seed)
    raw_words = [w for w in transcript.strip().split() if w]
    result: list[WordTimestamp] = []
    t = 0.25
    for idx, w in enumerate(raw_words):
        tok = _clean_token(w)
        if idx > 0:
            gap = float(max(0.02, rng.normal(base_gap_sec, 0.03)))
            if tok in HESITATIONS:
                gap += float(max(0.25, rng.normal(long_pause_sec * 0.7, 0.12)))
            elif _is_content_noun(tok):
                gap += float(max(0.02, rng.normal(pre_noun_pause_sec, 0.05)))
            elif rng.random() < long_pause_prob:
                gap += float(max(0.45, rng.normal(long_pause_sec, 0.15)))
            if raw_words[idx - 1].endswith((".", "?", "!", "...")):
                gap += 0.22
            t += gap
        dur = float(max(0.14, rng.normal(avg_word_sec, 0.06) + 0.015 * min(len(tok), 10)))
        result.append(WordTimestamp(word=w, start=round(t, 3), end=round(t + dur, 3)))
        t += dur
    return result
