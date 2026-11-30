"""Turn tracking findings into a short business summary."""

from __future__ import annotations

import os
from pathlib import Path

import openai
from dotenv import load_dotenv

FALLBACK = "Upgrade to Pro to unlock AI-driven insights."
ROOT = Path(__file__).resolve().parents[1]


def generate_summary(findings: list) -> str:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key == "my_key_here":
        return FALLBACK

    prompt = (
        "You are a Senior Data Product Manager. I just ran a tracking health audit "
        f"on my app. Here are the bugs found: {findings}. Write a 2-paragraph "
        "executive summary explaining why these tracking issues are dangerous for "
        "the business and what the engineering team needs to fix first."
    )
    try:
        response = openai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            timeout=20,
        )
    except Exception:
        return FALLBACK

    text = response.choices[0].message.content
    if not text or not text.strip():
        return FALLBACK
    return text.strip()
