"""Signal 2: Stylometric heuristics (pure Python)."""

import math
import re
import statistics


def analyze_stylometric(text: str) -> float:
    """
    Return ai_likelihood score 0-1 based on structural writing patterns.
    Higher score = more AI-like structure.
    """
    text = text.strip()
    if len(text) < 30:
        return 0.50

    sentences = _split_sentences(text)
    words = _tokenize_words(text)

    if len(sentences) < 2 or len(words) < 10:
        return 0.50

    variance_score = _sentence_length_variance_score(sentences)
    ttr_score = _type_token_ratio_score(words)
    punctuation_score = _punctuation_uniformity_score(text, sentences)

    combined = 0.40 * variance_score + 0.35 * ttr_score + 0.25 * punctuation_score
    return round(max(0.0, min(1.0, combined)), 4)


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[.!?]+", text)
    return [p.strip() for p in parts if p.strip()]


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z']+", text.lower())


def _sentence_length_variance_score(sentences: list[str]) -> float:
    """Low variance in sentence length suggests AI; humans vary more."""
    lengths = [len(_tokenize_words(s)) for s in sentences]
    if len(lengths) < 2:
        return 0.50

    mean_len = statistics.mean(lengths)
    if mean_len == 0:
        return 0.50

    stdev = statistics.stdev(lengths)
    coefficient_of_variation = stdev / mean_len

    # CV < 0.3 → very uniform (AI-like); CV > 0.8 → very variable (human-like)
    if coefficient_of_variation >= 0.8:
        return 0.15
    if coefficient_of_variation <= 0.3:
        return 0.85
    # Linear interpolation between 0.3 and 0.8
    return 0.85 - ((coefficient_of_variation - 0.3) / 0.5) * 0.70


def _type_token_ratio_score(words: list[str]) -> float:
    """Very low or very uniform TTR can suggest AI repetition patterns."""
    if not words:
        return 0.50

    ttr = len(set(words)) / len(words)

    # Mid-range TTR (0.5-0.75) is typical of AI; very high TTR is human-rich vocab
    if ttr >= 0.85:
        return 0.20
    if ttr <= 0.45:
        return 0.75
    if 0.55 <= ttr <= 0.72:
        return 0.65
    return 0.45


def _punctuation_uniformity_score(text: str, sentences: list[str]) -> float:
    """AI tends toward consistent punctuation density across sentences."""
    if len(sentences) < 2:
        return 0.50

    densities = []
    for sentence in sentences:
        if not sentence:
            continue
        punct_count = len(re.findall(r"[,;:—\-\"'()]", sentence))
        densities.append(punct_count / max(len(sentence), 1))

    if len(densities) < 2:
        return 0.50

    stdev = statistics.stdev(densities)
    # Low stdev in punctuation density → uniform → AI-like
    if stdev <= 0.01:
        return 0.80
    if stdev >= 0.06:
        return 0.25
    return 0.80 - ((stdev - 0.01) / 0.05) * 0.55
