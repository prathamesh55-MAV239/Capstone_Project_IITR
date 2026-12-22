"""Reusable, non-normalizing record schema validator for Part A."""

from __future__ import annotations

import math
from typing import Any, Mapping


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
    if isinstance(value, str) and value.strip() == "":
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
    print(
        "schema_check.py is a reusable validator library. "
        "Run part_a_clean.py after generating data/ to produce validation_report.csv."
    )
