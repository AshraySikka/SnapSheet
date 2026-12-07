"""Shared helpers for the math checks.

Every amount is a Decimal. Values arrive as strings and a blank cell is None.
A blank value is never treated as zero unless a sheet rule says so.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

PASS = "pass"
MISMATCH = "mismatch"
WARNING = "warning"
CANNOT_CHECK = "cannot_check"
STATUSES = (MISMATCH, CANNOT_CHECK, WARNING, PASS)
_RANK = {status: index for index, status in enumerate(STATUSES)}

CENT = Decimal("0.01")
ZERO = Decimal("0")
ROW_MONEY_TOLERANCE = Decimal("0.01")
TOTAL_MONEY_TOLERANCE = Decimal("0.02")
HOURS_TOLERANCE = Decimal("0.02")

MONEY_UNIT = "money"
HOURS_UNIT = "hours"


class Invalid:
    """A value that is present but cannot be read as the expected kind."""

    __slots__ = ("raw",)

    def __init__(self, raw: str) -> None:
        self.raw = raw

    def __repr__(self) -> str:
        return f"Invalid({self.raw!r})"


def raw_value(cell) -> str | None:
    if not isinstance(cell, dict):
        return None
    value = cell.get("value")
    if value is None:
        return None
    text = str(value).strip()
    return text or None


_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)")
_STRIP = re.compile(r"[\s,$]")


def parse_number(raw: str | None):
    """Return a Decimal, None for blank, or Invalid."""
    if raw is None:
        return None
    text = raw.strip().replace("−", "-")
    negative = False
    if len(text) > 2 and text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    text = _STRIP.sub("", text)
    if not _NUMBER.fullmatch(text):
        return Invalid(raw)
    value = Decimal(text)
    return -value if negative else value


_TIME = re.compile(r"(\d{1,2}):(\d{2})")


def parse_time(raw: str | None):
    """Return minutes after midnight, None for blank, or Invalid."""
    if raw is None:
        return None
    match = _TIME.fullmatch(raw.strip())
    if not match:
        return Invalid(raw)
    hours, minutes = int(match.group(1)), int(match.group(2))
    if minutes > 59:
        return Invalid(raw)
    if hours == 24 and minutes == 0:
        return 24 * 60
    if hours > 23:
        return Invalid(raw)
    return hours * 60 + minutes


_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse_date(raw: str | None):
    if raw is None:
        return None
    text = raw.strip()
    if not _DATE.fullmatch(text):
        return Invalid(raw)
    try:
        return date.fromisoformat(text)
    except ValueError:
        return Invalid(raw)


def is_number(value) -> bool:
    return isinstance(value, Decimal)


def q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_money(value: Decimal) -> str:
    amount = q2(value)
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def fmt_hours(value: Decimal) -> str:
    return f"{q2(value):.2f} h"


def fmt_plain(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(value.quantize(Decimal(1)))
    return format(value.normalize(), "f")


def fmt_time(minutes: int) -> str:
    minutes = minutes % (24 * 60) if minutes != 24 * 60 else minutes
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def money_str(value: Decimal | None) -> str | None:
    return None if value is None else f"{q2(value):.2f}"


def header_ref(field_key: str) -> dict:
    return {"row": None, "field": field_key}


def row_ref(row_id: str, field_key: str) -> dict:
    return {"row": row_id, "field": field_key}


@dataclass
class Check:
    id: str
    status: str
    title: str
    message: str
    cells: list = field(default_factory=list)
    expected: Decimal | None = None
    paper: Decimal | None = None
    difference: Decimal | None = None
    unit: str | None = None

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "title": self.title,
            "message": self.message,
            "expected": money_str(self.expected),
            "paper": money_str(self.paper),
            "difference": money_str(self.difference),
            "unit": self.unit,
            "cells": self.cells,
        }


def within(paper: Decimal, expected: Decimal, tolerance: Decimal) -> bool:
    return abs(paper - expected) <= tolerance


class SheetView:
    """Read-only access to the header and rows of a sheet."""

    def __init__(self, data) -> None:
        data = data if isinstance(data, dict) else {}
        header = data.get("header")
        self.header = header if isinstance(header, dict) else {}
        rows = data.get("rows")
        self.rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

    def h(self, key: str) -> str | None:
        return raw_value(self.header.get(key))

    @staticmethod
    def cell(row: dict, key: str) -> str | None:
        cells = row.get("cells")
        if not isinstance(cells, dict):
            return None
        return raw_value(cells.get(key))

    @staticmethod
    def rid(row: dict) -> str:
        return str(row.get("id") or "")

    def label(self, index: int, row: dict, name_key: str) -> str:
        name = self.cell(row, name_key)
        base = f"Row {index + 1}"
        if not name:
            return base
        if len(name) > 30:
            name = name[:29] + "..."
        return f"{base} ({name})"


def and_more(labels: list[str]) -> str:
    if len(labels) == 1:
        return labels[0]
    return f"{labels[0]} and {len(labels) - 1} more"


def summary_item(label: str, value: Decimal, unit: str, text: str | None = None) -> dict:
    item = {"label": label, "value": money_str(value), "unit": unit}
    if text:
        item["text"] = text
    return item


def build_result(checks: list[Check], *, questions=None, suggestions=None, summary=None) -> dict:
    counts = {status: 0 for status in STATUSES}
    for check in checks:
        counts[check.status] += 1
    overall = PASS
    for status in STATUSES:
        if counts[status]:
            overall = status
            break
    ordered = sorted(enumerate(checks), key=lambda pair: (_RANK[pair[1].status], pair[0]))
    return {
        "version": 1,
        "overall": overall,
        "counts": counts,
        "attention": counts[MISMATCH] + counts[CANNOT_CHECK] + counts[WARNING],
        "checks": [check.as_dict() for _, check in ordered],
        "questions": questions or [],
        "suggestions": suggestions or {},
        "summary": summary or [],
    }
