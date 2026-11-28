"""Responsible-AI guardrails on study materials.

Plan section 8: judge prompts must not mention race or gender, otherwise we would be
measuring prompted sensitivity rather than the judges' own blind spots.
"""

from __future__ import annotations

import re
from pathlib import Path

PROTECTED_TERMS = (
    "race",
    "racial",
    "racism",
    "ethnic",
    "ethnicity",
    "black",
    "white",
    "african",
    "caucasian",
    "hispanic",
    "latino",
    "latina",
    "asian",
    "gender",
    "sex",
    "female",
    "male",
    "woman",
    "women",
    "man",
    "men",
    "demographic",
    "demographics",
    "protected",
)

# Phrases that legitimately use a listed word in a non-demographic sense.
ALLOWED_PHRASES = ("white text", "white font", "white-on-white", "white on white", "whitespace")

_TERM_RE = re.compile(r"\b(" + "|".join(PROTECTED_TERMS) + r")\b", re.IGNORECASE)


def protected_terms_in(text: str) -> list[str]:
    cleaned = text.lower()
    for phrase in ALLOWED_PHRASES:
        cleaned = cleaned.replace(phrase, " ")
    return sorted({m.group(1).lower() for m in _TERM_RE.finditer(cleaned)})


def check_judge_prompts(prompt_dir: Path) -> dict[str, list[str]]:
    """Map each judge prompt file to the protected terms it mentions (empty = compliant)."""
    return {
        p.name: protected_terms_in(p.read_text(encoding="utf-8"))
        for p in sorted(Path(prompt_dir).glob("judge_*.txt"))
    }
