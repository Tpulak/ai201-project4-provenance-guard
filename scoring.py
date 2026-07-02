"""Combine detection signals into a calibrated confidence score."""

LLM_WEIGHT = 0.55
STYLometric_WEIGHT = 0.45
DISAGREEMENT_THRESHOLD = 0.30
HIGH_AI_THRESHOLD = 0.75
UNCERTAIN_THRESHOLD = 0.40


def combine_scores(llm_score: float, stylometric_score: float) -> float:
    """
    Combine two signal scores into a single AI-likelihood confidence score.
    Applies disagreement penalty and false-positive protection.
    """
    base = LLM_WEIGHT * llm_score + STYLometric_WEIGHT * stylometric_score
    disagreement = abs(llm_score - stylometric_score)

    # Strong LLM AI signal: trust semantic analysis over structural heuristics
    if llm_score >= 0.85:
        base = max(base, 0.78)

    # False-positive protection: stylometrics strongly human, LLM says AI
    elif stylometric_score < 0.35 and llm_score > 0.70:
        base = min(base, 0.65)

    # General disagreement: pull toward uncertain when signals conflict
    elif disagreement > DISAGREEMENT_THRESHOLD:
        base = base * 0.70 + 0.50 * 0.30

    return round(max(0.0, min(1.0, base)), 2)


def attribution_from_confidence(confidence: float) -> str:
    """Map confidence score to attribution category."""
    if confidence >= HIGH_AI_THRESHOLD:
        return "likely_ai"
    if confidence < UNCERTAIN_THRESHOLD:
        return "likely_human"
    return "uncertain"
