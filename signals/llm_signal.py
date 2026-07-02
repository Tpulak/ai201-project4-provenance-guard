"""Signal 1: LLM-based AI detection via Groq."""

import json
import os
import re

from groq import Groq

MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are an expert at distinguishing AI-generated text from human-written text.
Analyze the provided text and respond with ONLY valid JSON in this exact format:
{"ai_likelihood": 0.0, "rationale": "brief explanation"}

ai_likelihood must be a float between 0.0 and 1.0 where:
- 0.0 = almost certainly human-written
- 1.0 = almost certainly AI-generated

Consider: generic phrasing, transitional filler ("Furthermore", "It is important to note"),
overly balanced structure, lack of personal voice, and unnatural polish."""


def analyze_llm(text: str) -> tuple[float, str]:
    """Return (ai_likelihood score 0-1, rationale string)."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set in environment")

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Analyze this text:\n\n{text[:4000]}",
            },
        ],
        temperature=0.1,
        max_tokens=256,
    )

    raw = response.choices[0].message.content.strip()
    return _parse_response(raw)


def _parse_response(raw: str) -> tuple[float, str]:
    """Extract ai_likelihood from model JSON response."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{[^{}]*\}", raw, re.DOTALL)
        if not match:
            raise ValueError(f"Could not parse LLM response: {raw[:200]}")
        data = json.loads(match.group())

    score = float(data.get("ai_likelihood", 0.5))
    score = max(0.0, min(1.0, score))
    rationale = str(data.get("rationale", ""))
    return score, rationale
