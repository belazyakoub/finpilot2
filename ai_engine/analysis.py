"""Ready-made AI tasks built on the assistant: executive summary, weaknesses, report commentary."""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .assistant import AIAnswer, Assistant
from .tools import AIContext

QUICK_PROMPTS: Dict[str, str] = {
    "summary": ("Write an executive summary of the company's financial position and performance using your tools. "
                "Cover profitability, liquidity, solvency and cash flow where data exists. Cite the evidence."),
    "weaknesses": ("Identify potential financial weaknesses and risks supported by the data. Use the risk indicators "
                   "and the ratios. Distinguish facts from interpretation and say what to verify."),
    "changes": ("Explain the main changes in financial performance between the periods and the likely drivers "
                "the figures suggest. Do not assert causes you cannot see in the data."),
    "ratios": "Explain each available indicator in simple language with its formula and what the result means here.",
}


def quick_answer(assistant: Assistant, ctx: AIContext, kind: str, level: str = "intermediate") -> AIAnswer:
    return assistant.ask([{"role": "user", "content": QUICK_PROMPTS[kind]}], ctx, mode="analyst", level=level)


REPORT_PROMPT = (
    "Using your tools, prepare content for a financial report with EXACTLY these three sections, each starting "
    "with the heading shown: '## Executive summary', '## Observations', '## Recommendations'. "
    "Observations: facts then interpretation, each with its evidence. Recommendations: only those justified by "
    "the evidence, each with the reason and what to verify first. Keep each section under 250 words.")


def report_commentary(assistant: Assistant, ctx: AIContext) -> Tuple[Dict[str, str], List[str]]:
    """Return ({'summary','observations','recommendations'}, warnings)."""
    answer = assistant.ask([{"role": "user", "content": REPORT_PROMPT}], ctx, mode="analyst")
    sections = {"summary": "", "observations": "", "recommendations": ""}
    parts = re.split(r"(?im)^\s*#{1,3}\s*(executive summary|observations|recommendations)\s*$", answer.text)
    if len(parts) >= 3:
        for head, body in zip(parts[1::2], parts[2::2]):
            key = {"executive summary": "summary"}.get(head.lower(), head.lower())
            sections[key] = body.strip()
    else:
        sections["observations"] = answer.text
    return sections, answer.warnings
