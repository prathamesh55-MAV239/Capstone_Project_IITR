"""Reusable, non-normalizing record schema validator for Part A."""

from __future__ import annotations

import math
from typing import Any, Mapping

SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {"type": "str", "required": True, "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]},
    "contract": {"type": "str", "required": True, "allowed": ["month-to-month", "one-year", "two-year"]},
    "tenure_months": {"type": "int", "required": True, "min": 1, "max": 72},
    "monthly_charges_inr": {"type": "float", "required": True, "min": 1, "max": 3000},
    "support_calls_30d": {"type": "int", "required": True, "min": 0, "max": 20},
    "autopay": {"type": "str", "required": True, "allowed": ["Yes", "No"]},
}

MISSING_TOKENS = {"", "NA", "null", "None"}


def safe_int(value: Any) -> int | None:
    """Convert value to int without coercion from floats or booleans."""
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def safe_float(value: Any) -> float | None:
    """Convert value to a finite float, rejecting booleans and non-numeric strings."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() in MISSING_TOKENS:
        return True
    return False


def validate_record(
    record: Mapping[str, Any],
    schema: Mapping[str, Mapping[str, Any]],
) -> list[tuple[str, str]]:
    """Validate a single record against schema without normalizing values.

    Check order per field: required -> type -> min -> max -> allowed.
    Returns a list of (field_name, rule_name) violations.
    """
    violations: list[tuple[str, str]] = []

    for field, rules in schema.items():
        raw = record.get(field)
        required = bool(rules.get("required", False))

        if _is_missing(raw):
            if required:
                violations.append((field, "required"))
            continue

        field_type = rules.get("type")
        parsed: Any = raw

        if field_type == "int":
            parsed = safe_int(raw)
            if parsed is None:
                violations.append((field, "type"))
                continue
        elif field_type == "float":
            parsed = safe_float(raw)
            if parsed is None:
                violations.append((field, "type"))
                continue
        elif field_type == "str":
            if not isinstance(raw, str):
                violations.append((field, "type"))
                continue

        if "min" in rules and rules["min"] is not None:
            if parsed < rules["min"]:
                violations.append((field, "min"))

        if "max" in rules and rules["max"] is not None:
            if parsed > rules["max"]:
                violations.append((field, "max"))

        if "allowed" in rules and rules["allowed"] is not None:
            if parsed not in rules["allowed"]:
                violations.append((field, "allowed"))

    return violations


if __name__ == "__main__":
    print("schema_check.py ready. Run part_a_clean.py to generate outputs/validation_report.csv.")
