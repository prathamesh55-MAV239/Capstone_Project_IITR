"""Single-source extraction contract used for both prompt generation and validation (Part E1)."""

from __future__ import annotations

import json
import math
from typing import Any

CONTRACT: dict[str, dict[str, Any]] = {
    "reasoning": {"type": "string", "description": "one sentence"},
    "customer_name": {"type": "string_or_null"},
    "product": {"type": "string_or_null"},
    "issue_type": {"type": "enum", "allowed": ["billing", "technical", "cancellation", "other"]},
    "urgency": {"type": "enum", "allowed": ["urgent", "normal", "low"]},
    "refund_requested": {"type": "boolean"},
    "amount_inr": {"type": "number_or_null"},
}


def clean_for_prompt(text: str) -> str:
    """Remove shouting exclamation marks and collapse repeated whitespace."""
    return " ".join(text.replace("!", "").split())


def _serialize_contract() -> str:
    lines = []
    for key, spec in CONTRACT.items():
        kind = spec["type"]
        if kind == "enum":
            lines.append(f"- {key}: one of {', '.join(spec['allowed'])}")
        elif kind == "string":
            desc = spec.get("description", "string")
            lines.append(f"- {key}: string ({desc})")
        elif kind == "string_or_null":
            lines.append(f"- {key}: string or null")
        elif kind == "boolean":
            lines.append(f"- {key}: boolean")
        elif kind == "number_or_null":
            lines.append(f"- {key}: number or null")
    return "\n".join(lines)


def build_prompt(text: str, feedback: str = "") -> str:
    """Build extraction prompt with contract from CONTRACT dict and MESSAGE: always last."""
    parts = [
        "Write only valid JSON following this contract:",
        _serialize_contract(),
    ]
    if feedback:
        parts.append(feedback)
    parts.append(f"MESSAGE: {text}")
    return "\n".join(parts)


def parse(raw: str) -> dict[str, Any]:
    """Strictly parse raw JSON text into a dict without repairing or stripping fences."""
    if not isinstance(raw, str):
        raise ValueError("Response must be a JSON string")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Parsed JSON must be an object")
    return parsed


def check(result: dict[str, Any]) -> list[str]:
    """Validate parsed JSON object against the single CONTRACT definition."""
    problems: list[str] = []
    for key, spec in CONTRACT.items():
        if key not in result:
            problems.append(f"missing key {key}")
            continue
        val = result[key]
        kind = spec["type"]
        if kind == "string":
            if not isinstance(val, str):
                problems.append(f"{key} must be a string")
        elif kind == "string_or_null":
            if val is not None and not isinstance(val, str):
                problems.append(f"{key} must be a string or null")
        elif kind == "enum":
            if not isinstance(val, str) or val not in spec["allowed"]:
                problems.append(f"{key} must be one of {spec['allowed']}")
        elif kind == "boolean":
            if not isinstance(val, bool):
                problems.append(f"{key} must be a boolean")
        elif kind == "number_or_null":
            if val is not None:
                if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
                    problems.append(f"{key} must be a number or null")
    return problems
