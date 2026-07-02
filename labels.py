"""Transparency label generation for end users."""

from scoring import HIGH_AI_THRESHOLD, UNCERTAIN_THRESHOLD


def generate_label(confidence: float) -> str:
    """Return the transparency label text for a given AI-likelihood confidence score."""
    pct = round(confidence * 100)

    if confidence >= HIGH_AI_THRESHOLD:
        return (
            f"Likely AI-generated — Our analysis indicates this content was probably "
            f"written with AI assistance (AI likelihood: {pct}%). The writing patterns "
            f"closely match known AI-generated text. If you wrote this yourself, you can "
            f"submit an appeal for human review."
        )

    if confidence < UNCERTAIN_THRESHOLD:
        return (
            f"Likely human-written — Our analysis indicates this content was probably "
            f"written by a person (AI likelihood: {pct}%). The writing shows natural "
            f"variation and personal style typical of human authors."
        )

    return (
        f"Attribution uncertain — We could not confidently determine whether this content "
        f"is human-written or AI-generated (AI likelihood: {pct}%). Our checks produced "
        f"mixed or inconclusive signals. No definitive attribution label is shown to readers "
        f"until further review. You may submit an appeal if you'd like a human reviewer to "
        f"evaluate this content."
    )
