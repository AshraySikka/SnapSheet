"""Sheet data shape: validation, AI ingest, review state and derived fields.

Data looks like:
    {"header": {field: cell}, "rows": [{"id": "x0", "cells": {field: cell}}]}
and every cell is {"value": str | None, "confidence": "high"|"medium"|"low",
"note": str, "verified": bool}. A blank cell is None, never zero.

Rows read by AI get ids x0, x1... so each one maps back to the same index in
the original AI output. Rows added by hand get random ids starting with n.
"""
from __future__ import annotations

import re
import secrets
from datetime import date

from .math_engine.common import Invalid, parse_date, parse_number, parse_time, raw_value
from .sheet_types import (
    CATEGORY,
    DATE,
    NON_NEGATIVE_KINDS,
    NUMBER_KINDS,
    TEXT,
    TIME,
    TRADES,
    SheetTypeDef,
    normalize_category,
)

MAX_ROWS = 300
MAX_VALUE_LENGTH = 500
MAX_NOTE_LENGTH = 500
CONFIDENCES = ("high", "medium", "low")
CELL_KEYS = {"value", "confidence", "note", "verified"}
ROW_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")


class DataError(ValueError):
    """Raised with a readable message when submitted data is not valid."""


def empty_cell() -> dict:
    return {"value": None, "confidence": "high", "note": "", "verified": False}


def new_row_id() -> str:
    return "n" + secrets.token_hex(5)


def empty_data(type_def: SheetTypeDef, rows: int = 0) -> dict:
    return {
        "header": {f.key: empty_cell() for f in type_def.header},
        "rows": [blank_row(type_def) for _ in range(rows)],
    }


def blank_row(type_def: SheetTypeDef) -> dict:
    return {"id": new_row_id(), "cells": {f.key: empty_cell() for f in type_def.row}}


def _clean_cell(raw, where: str) -> dict:
    if raw is None:
        return empty_cell()
    if not isinstance(raw, dict):
        raise DataError(f"{where} must be an object.")
    unknown = set(raw) - CELL_KEYS
    if unknown:
        raise DataError(f"{where} has unknown keys: {', '.join(sorted(unknown))}.")
    value = raw.get("value")
    if value is not None and not isinstance(value, str):
        raise DataError(f"{where}: value must be text or null.")
    if isinstance(value, str):
        value = value.strip() or None
        if value and len(value) > MAX_VALUE_LENGTH:
            raise DataError(f"{where}: value is too long.")
    confidence = raw.get("confidence", "high")
    if confidence not in CONFIDENCES:
        raise DataError(f"{where}: confidence must be high, medium or low.")
    note = raw.get("note") or ""
    if not isinstance(note, str):
        raise DataError(f"{where}: note must be text.")
    if len(note) > MAX_NOTE_LENGTH:
        raise DataError(f"{where}: note is too long.")
    verified = raw.get("verified", False)
    if not isinstance(verified, bool):
        raise DataError(f"{where}: verified must be true or false.")
    return {"value": value, "confidence": confidence, "note": note.strip(), "verified": verified}


def clean_data(type_def: SheetTypeDef, payload) -> dict:
    """Validate data sent by the client. Never changes values, only trims blanks."""
    if not isinstance(payload, dict):
        raise DataError("Data must be an object with header and rows.")
    unknown_top = set(payload) - {"header", "rows"}
    if unknown_top:
        raise DataError(f"Unknown data keys: {', '.join(sorted(unknown_top))}.")
    header_in = payload.get("header") or {}
    rows_in = payload.get("rows") or []
    if not isinstance(header_in, dict) or not isinstance(rows_in, list):
        raise DataError("Header must be an object and rows must be a list.")
    unknown = set(header_in) - set(type_def.header_keys)
    if unknown:
        raise DataError(f"Unknown sheet fields: {', '.join(sorted(unknown))}.")
    header = {f.key: _clean_cell(header_in.get(f.key), f.label) for f in type_def.header}

    if len(rows_in) > MAX_ROWS:
        raise DataError(f"A sheet can have at most {MAX_ROWS} rows.")
    rows = []
    seen = set()
    for index, row in enumerate(rows_in, start=1):
        if not isinstance(row, dict):
            raise DataError(f"Row {index} must be an object.")
        row_id = row.get("id")
        if not isinstance(row_id, str) or not ROW_ID.fullmatch(row_id):
            raise DataError(f"Row {index} has a missing or bad id.")
        if row_id in seen:
            raise DataError(f"Row {index} repeats an id.")
        seen.add(row_id)
        cells_in = row.get("cells") or {}
        if not isinstance(cells_in, dict):
            raise DataError(f"Row {index} cells must be an object.")
        unknown = set(cells_in) - set(type_def.row_keys)
        if unknown:
            raise DataError(f"Row {index} has unknown fields: {', '.join(sorted(unknown))}.")
        rows.append(
            {
                "id": row_id,
                "cells": {f.key: _clean_cell(cells_in.get(f.key), f"Row {index} {f.label}") for f in type_def.row},
            }
        )
    return {"header": header, "rows": rows}


def _ingest_cell(cell, field_kind: str) -> dict:
    cell = cell if isinstance(cell, dict) else {}
    value = cell.get("value")
    value = value.strip() if isinstance(value, str) else None
    value = (value or None) and value[:MAX_VALUE_LENGTH]
    if value and field_kind == CATEGORY:
        value = normalize_category(value) or value
    confidence = cell.get("confidence") if cell.get("confidence") in CONFIDENCES else "medium"
    note = cell.get("note") if isinstance(cell.get("note"), str) else ""
    return {"value": value, "confidence": confidence, "note": note.strip()[:MAX_NOTE_LENGTH], "verified": False}


def ingest_extraction(type_def: SheetTypeDef, extracted: dict) -> dict:
    """Turn AI output (already schema-checked) into editable data."""
    header_in = extracted.get("header") or {}
    rows_in = extracted.get("rows") or []
    header = {f.key: _ingest_cell(header_in.get(f.key), f.kind) for f in type_def.header}
    rows = [
        {"id": f"x{index}", "cells": {f.key: _ingest_cell(row.get(f.key), f.kind) for f in type_def.row}}
        for index, row in enumerate(rows_in[:MAX_ROWS])
    ]
    return {"header": header, "rows": rows}


def original_value(type_def: SheetTypeDef, extracted, row_id: str | None, field_key: str):
    """Return (found, value) for the AI's original reading of a cell."""
    if not isinstance(extracted, dict):
        return False, None
    if row_id is None:
        field = type_def.header_field(field_key)
        cell = (extracted.get("header") or {}).get(field_key)
    else:
        if not (row_id.startswith("x") and row_id[1:].isdigit()):
            return False, None
        index = int(row_id[1:])
        rows = extracted.get("rows") or []
        if index >= len(rows) or not isinstance(rows[index], dict):
            return False, None
        field = type_def.row_field(field_key)
        cell = rows[index].get(field_key)
    if field is None:
        return False, None
    return True, _ingest_cell(cell, field.kind)["value"]


def is_edited(type_def: SheetTypeDef, extracted, row_id: str | None, field_key: str, current) -> bool:
    found, original = original_value(type_def, extracted, row_id, field_key)
    return (not found) or original != current


def value_is_valid(kind: str, value: str | None) -> bool:
    if value is None or kind == TEXT:
        return True
    if kind in NUMBER_KINDS:
        parsed = parse_number(value)
        if isinstance(parsed, Invalid):
            return False
        return not (kind in NON_NEGATIVE_KINDS and parsed < 0)
    if kind == TIME:
        return not isinstance(parse_time(value), Invalid)
    if kind == DATE:
        return not isinstance(parse_date(value), Invalid)
    if kind == CATEGORY:
        return normalize_category(value) is not None
    return True


def _ref(row_id, field_key):
    return {"row": row_id, "field": field_key}


def review_state(type_def: SheetTypeDef, data: dict, extracted, math_result: dict | None) -> dict:
    """What still blocks approval, and whether open check issues need an acknowledgement."""
    header = data.get("header") or {}
    rows = data.get("rows") or []
    missing, invalid, unreviewed = [], [], []

    def inspect(row_id, field, cell, required):
        value = raw_value(cell)
        if required and value is None:
            missing.append(_ref(row_id, field.key))
        if value is not None and not value_is_valid(field.kind, value):
            invalid.append(_ref(row_id, field.key))
        if (
            isinstance(cell, dict)
            and cell.get("confidence") == "low"
            and not cell.get("verified")
            and not is_edited(type_def, extracted, row_id, field.key, value)
        ):
            unreviewed.append(_ref(row_id, field.key))

    for field in type_def.header:
        inspect(None, field, header.get(field.key), field.key in type_def.required_header)
    for group in type_def.required_header_any:
        if all(raw_value(header.get(key)) is None for key in group):
            missing.extend(_ref(None, key) for key in group)
    for row in rows:
        cells = row.get("cells") or {}
        for field in type_def.row:
            inspect(row.get("id"), field, cells.get(field.key), field.key in type_def.required_row)

    blockers = []
    if not rows:
        blockers.append({"code": "no_rows", "message": "Add at least one row.", "cells": []})
    if missing:
        count = len(missing)
        message = f"Fill in {count} required field{'s' if count != 1 else ''}."
        if type_def.key == TRADES and any(m["field"] in ("job_number", "client_or_job_name") for m in missing):
            message += " A job sheet needs a job number or a client name."
        blockers.append({"code": "missing_required", "message": message, "cells": missing})
    if invalid:
        count = len(invalid)
        blockers.append(
            {
                "code": "invalid_values",
                "message": f"Fix {count} value{'s' if count != 1 else ''} that {'are' if count != 1 else 'is'} not a valid number, date or time.",
                "cells": invalid,
            }
        )
    if unreviewed:
        count = len(unreviewed)
        blockers.append(
            {
                "code": "unreviewed_low_confidence",
                "message": f"Check {count} unclear cell{'s' if count != 1 else ''}. Edit {'each one' if count != 1 else 'it'} or mark it as checked.",
                "cells": unreviewed,
            }
        )
    open_issues = [
        c for c in (math_result or {}).get("checks", []) if c.get("status") in ("mismatch", "cannot_check")
    ]
    return {
        "blockers": blockers,
        "can_approve": not blockers,
        "needs_acknowledgement": bool(open_issues),
        "open_issues": len(open_issues),
    }


def sheet_date_of(data: dict) -> date | None:
    parsed = parse_date(raw_value((data.get("header") or {}).get("sheet_date")))
    return parsed if isinstance(parsed, date) else None


def auto_title(type_def: SheetTypeDef, data: dict, is_sample: bool) -> str:
    header = data.get("header") or {}
    base = type_def.short_label
    if type_def.key == TRADES:
        job = raw_value(header.get("job_number"))
        client = raw_value(header.get("client_or_job_name"))
        parts = [f"Job {job}" if job else None, client]
        base = ", ".join(p for p in parts if p) or base
    day = sheet_date_of(data)
    title = f"{base}, {day.isoformat()}" if day else base
    title = title[:180]
    return f"Sample: {title}" if is_sample else title


def search_text(type_def: SheetTypeDef, data: dict, title: str) -> str:
    """Lowercase text for keyword search: names, job numbers, clients, items, notes, title."""
    parts = [title, type_def.label]
    header = data.get("header") or {}
    for field in type_def.header:
        if field.kind == TEXT:
            value = raw_value(header.get(field.key))
            if value:
                parts.append(value)
    for row in data.get("rows") or []:
        cells = row.get("cells") or {}
        for field in type_def.row:
            if field.kind == TEXT:
                value = raw_value(cells.get(field.key))
                if value:
                    parts.append(value)
    return " ".join(parts).lower()[:20000]


def clean_check_options(type_def: SheetTypeDef, options) -> dict:
    if not isinstance(options, dict):
        raise DataError("Check options must be an object.")
    allowed = {"split_by_hours"} if type_def.key == "restaurant_tip_split" else set()
    unknown = set(options) - allowed
    if unknown:
        raise DataError(f"Unknown check options: {', '.join(sorted(unknown))}.")
    cleaned = {}
    if "split_by_hours" in options:
        value = options["split_by_hours"]
        if value not in (True, False, None):
            raise DataError("split_by_hours must be true, false or null.")
        cleaned["split_by_hours"] = value
    return cleaned
