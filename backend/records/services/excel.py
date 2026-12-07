"""Excel export for approved records.

Numbers, dates and times are written as real Excel values with formats.
Any text that starts with =, +, -, @, tab or carriage return is written as a
literal string, so a cell can never become a formula.
"""
from __future__ import annotations

import io
import re
from collections import OrderedDict
from datetime import date, time, timezone as dt_timezone
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .math_engine.common import parse_date, parse_number, parse_time, raw_value
from .sheet_types import (
    CATEGORY,
    COUNT,
    DATE,
    HOURS,
    MINUTES,
    MONEY,
    QUANTITY,
    SHEET_TYPES,
    TIME,
    get_type,
    normalize_category,
)

MONEY_FORMAT = '"$"#,##0.00'
HOURS_FORMAT = "0.00"
NUMBER_FORMAT = "General"
DATE_FORMAT = "yyyy-mm-dd"
TIME_FORMAT = "hh:mm"
DATETIME_FORMAT = "yyyy-mm-dd hh:mm"
FORMATS = {MONEY: MONEY_FORMAT, HOURS: HOURS_FORMAT, MINUTES: NUMBER_FORMAT, COUNT: NUMBER_FORMAT, QUANTITY: NUMBER_FORMAT}
UNIT_FORMATS = {"money": MONEY_FORMAT, "hours": HOURS_FORMAT}
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
STATUS_TEXT = {"pass": "Passed", "mismatch": "Mismatch", "warning": "Warning", "cannot_check": "Could not check"}
SOURCE_TEXT = {"claude": "Claude", "openai": "OpenAI", "sample": "Sample", "manual": "Entered by hand"}

BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
MUTED = Font(color="64748B")
HEADER_FILL = PatternFill("solid", fgColor="F1F5F9")
LINE = Side(style="thin", color="CBD5E1")
WRAP = Alignment(wrap_text=True, vertical="top")
MAX_WIDTH = 48


def set_text(cell, text) -> None:
    """Write text as literal text. Never a formula."""
    cell.value = text
    if isinstance(text, str) and text.startswith(FORMULA_STARTS):
        cell.data_type = "s"
        cell.quotePrefix = True


def write_value(cell, kind: str, raw: str | None) -> None:
    if raw is None:
        return
    if kind in FORMATS:
        value = parse_number(raw)
        if isinstance(value, Decimal):
            cell.value = value
            cell.number_format = FORMATS[kind]
            return
    elif kind == DATE:
        value = parse_date(raw)
        if isinstance(value, date):
            cell.value = value
            cell.number_format = DATE_FORMAT
            return
    elif kind == TIME:
        value = parse_time(raw)
        if isinstance(value, int) and value < 24 * 60:
            cell.value = time(value // 60, value % 60)
            cell.number_format = TIME_FORMAT
            return
    elif kind == CATEGORY:
        raw = normalize_category(raw) or raw
    set_text(cell, raw)


def write_amount(cell, value: str | None, unit: str | None) -> None:
    if value is None:
        return
    cell.value = Decimal(value)
    cell.number_format = UNIT_FORMATS.get(unit or "", NUMBER_FORMAT)


def _naive_utc(moment):
    return moment.astimezone(dt_timezone.utc).replace(tzinfo=None) if moment else None


def _header_cell(cell, text: str) -> None:
    set_text(cell, text)
    cell.font = BOLD
    cell.fill = HEADER_FILL
    cell.border = Border(bottom=LINE)


def _autosize(ws, min_width: int = 10) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None or (cell.alignment and cell.alignment.wrap_text):
                continue
            length = len(str(cell.value)) if not isinstance(cell.value, (Decimal, int, float)) else len(f"{cell.value:,.2f}") + 2
            widths[cell.column] = max(widths.get(cell.column, 0), length)
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = max(min_width, min(MAX_WIDTH, width + 2))


_BAD_TITLE = re.compile(r"[\[\]:*?/\\]")


def _sheet_title(text: str, used: set[str]) -> str:
    base = re.sub(r"\s+", " ", _BAD_TITLE.sub(" ", text)).strip()[:31].strip() or "Sheet"
    title, n = base, 2
    while title.lower() in used:
        suffix = f" {n}"
        title = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(title.lower())
    return title


def checks_summary(math_result: dict | None) -> str:
    counts = (math_result or {}).get("counts") or {}
    if not math_result:
        return "Not checked"
    if math_result.get("overall") == "pass":
        return "All checks passed"
    parts = []
    if counts.get("mismatch"):
        parts.append(f"{counts['mismatch']} mismatch{'es' if counts['mismatch'] != 1 else ''}")
    if counts.get("cannot_check"):
        parts.append(f"{counts['cannot_check']} not checked")
    if counts.get("warning"):
        parts.append(f"{counts['warning']} warning{'s' if counts['warning'] != 1 else ''}")
    return ", ".join(parts)


def _write_record_sheet(ws, record) -> None:
    type_def = get_type(record.sheet_type)
    data = record.data or {}
    rows = data.get("rows") or []
    header = data.get("header") or {}
    columns = type_def.row

    set_text(ws.cell(1, 1), record.title or type_def.label)
    ws.cell(1, 1).font = TITLE
    set_text(ws.cell(2, 1), f"{type_def.label}. Approved. {checks_summary(record.math_result)}.")
    ws.cell(2, 1).font = MUTED

    top = 4
    for j, field in enumerate(columns, start=1):
        _header_cell(ws.cell(top, j), field.label)
    r = top + 1
    for row in rows:
        cells = row.get("cells") or {}
        for j, field in enumerate(columns, start=1):
            write_value(ws.cell(r, j), field.kind, raw_value(cells.get(field.key)))
        r += 1
    last = r - 1
    ws.freeze_panes = ws.cell(top + 1, 1)
    if rows:
        ws.auto_filter.ref = f"A{top}:{get_column_letter(len(columns))}{last}"

    set_text(ws.cell(r, 1), "Total")
    ws.cell(r, 1).font = BOLD
    for j, field in enumerate(columns, start=1):
        if field.total and j > 1:
            numbers = [parse_number(raw_value((row.get("cells") or {}).get(field.key))) for row in rows]
            total = sum((n for n in numbers if isinstance(n, Decimal)), Decimal(0))
            cell = ws.cell(r, j)
            cell.value = total
            cell.number_format = FORMATS.get(field.kind, NUMBER_FORMAT)
            cell.font = BOLD
            cell.border = Border(top=LINE)

    r += 2
    set_text(ws.cell(r, 1), "Sheet details")
    ws.cell(r, 1).font = BOLD
    r += 1
    for field in type_def.header:
        set_text(ws.cell(r, 1), field.label)
        write_value(ws.cell(r, 2), field.kind, raw_value(header.get(field.key)))
        r += 1

    r += 1
    set_text(ws.cell(r, 1), "Checks")
    ws.cell(r, 1).font = BOLD
    r += 1
    for j, label in enumerate(["Result", "Check", "Details", "Expected", "On paper", "Difference"], start=1):
        _header_cell(ws.cell(r, j), label)
    r += 1
    for check in (record.math_result or {}).get("checks", []):
        set_text(ws.cell(r, 1), STATUS_TEXT.get(check["status"], check["status"]))
        set_text(ws.cell(r, 2), check["title"])
        set_text(ws.cell(r, 3), check["message"])
        ws.cell(r, 3).alignment = WRAP
        write_amount(ws.cell(r, 4), check.get("expected"), check.get("unit"))
        write_amount(ws.cell(r, 5), check.get("paper"), check.get("unit"))
        write_amount(ws.cell(r, 6), check.get("difference"), check.get("unit"))
        r += 1

    r += 1
    details = [
        ("Status", "Approved"),
        ("Approved at (UTC)", _naive_utc(record.approved_at)),
        ("Approved with open issues", "Yes" if record.approved_with_issues else "No"),
        ("Override note", record.override_note or "None"),
        ("Read by", SOURCE_TEXT.get(record.source, record.source or "Unknown")),
    ]
    for label, value in details:
        set_text(ws.cell(r, 1), label)
        ws.cell(r, 1).font = BOLD
        if hasattr(value, "year"):
            ws.cell(r, 2).value = value
            ws.cell(r, 2).number_format = DATETIME_FORMAT
        else:
            set_text(ws.cell(r, 2), value)
            ws.cell(r, 2).alignment = WRAP
        r += 1
    _autosize(ws)
    ws.column_dimensions["C"].width = max(ws.column_dimensions["C"].width or 0, 40)


def record_workbook(record) -> bytes:
    workbook = Workbook()
    ws = workbook.active
    ws.title = _sheet_title(record.title or get_type(record.sheet_type).short_label, set())
    _write_record_sheet(ws, record)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def batch_workbook(records) -> bytes:
    """One summary sheet, then one sheet per sheet type with every line."""
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    used = {"summary"}
    heads = ["Title", "Type", "Sheet date", "Key total", "Checks", "Approved with open issues",
             "Override note", "Approved at (UTC)", "Read by"]
    for j, label in enumerate(heads, start=1):
        _header_cell(summary.cell(1, j), label)

    groups: "OrderedDict[str, list]" = OrderedDict((key, []) for key in SHEET_TYPES)
    for i, record in enumerate(records, start=2):
        type_def = get_type(record.sheet_type)
        groups[record.sheet_type].append(record)
        key_field = type_def.header_field(type_def.key_total)
        set_text(summary.cell(i, 1), record.title)
        set_text(summary.cell(i, 2), type_def.label)
        if record.sheet_date:
            summary.cell(i, 3).value = record.sheet_date
            summary.cell(i, 3).number_format = DATE_FORMAT
        write_value(summary.cell(i, 4), key_field.kind, raw_value((record.data.get("header") or {}).get(key_field.key)))
        set_text(summary.cell(i, 5), checks_summary(record.math_result))
        set_text(summary.cell(i, 6), "Yes" if record.approved_with_issues else "No")
        set_text(summary.cell(i, 7), record.override_note or "")
        summary.cell(i, 8).value = _naive_utc(record.approved_at)
        summary.cell(i, 8).number_format = DATETIME_FORMAT
        set_text(summary.cell(i, 9), SOURCE_TEXT.get(record.source, record.source))
    count = len(records)
    summary.freeze_panes = "A2"
    if count:
        summary.auto_filter.ref = f"A1:{get_column_letter(len(heads))}{count + 1}"
    _autosize(summary)

    for type_key, group in groups.items():
        if not group:
            continue
        type_def = get_type(type_key)
        ws = workbook.create_sheet(_sheet_title(type_def.label, used))
        header_fields = [f for f in type_def.header if f.key != "sheet_date"]
        labels = ["Record", "Sheet date"] + [f.label for f in type_def.row] + [f.label for f in header_fields] + ["Checks", "Override note"]
        for j, label in enumerate(labels, start=1):
            _header_cell(ws.cell(1, j), label)
        r = 2
        for record in group:
            data = record.data or {}
            header = data.get("header") or {}
            for row in data.get("rows") or []:
                cells = row.get("cells") or {}
                set_text(ws.cell(r, 1), record.title)
                if record.sheet_date:
                    ws.cell(r, 2).value = record.sheet_date
                    ws.cell(r, 2).number_format = DATE_FORMAT
                j = 3
                for field in type_def.row:
                    write_value(ws.cell(r, j), field.kind, raw_value(cells.get(field.key)))
                    j += 1
                for field in header_fields:
                    write_value(ws.cell(r, j), field.kind, raw_value(header.get(field.key)))
                    j += 1
                set_text(ws.cell(r, j), checks_summary(record.math_result))
                set_text(ws.cell(r, j + 1), record.override_note or "")
                r += 1
        last = r - 1
        ws.freeze_panes = "A2"
        if last >= 2:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(labels))}{last}"
        set_text(ws.cell(r, 1), "Total")
        ws.cell(r, 1).font = BOLD
        for offset, field in enumerate(type_def.row):
            if not field.total:
                continue
            col = 3 + offset
            total = Decimal(0)
            for row_index in range(2, r):
                value = ws.cell(row_index, col).value
                if isinstance(value, Decimal):
                    total += value
            cell = ws.cell(r, col)
            cell.value = total
            cell.number_format = FORMATS.get(field.kind, NUMBER_FORMAT)
            cell.font = BOLD
            cell.border = Border(top=LINE)
        _autosize(ws)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def record_filename(record) -> str:
    type_def = get_type(record.sheet_type)
    day = record.sheet_date.isoformat() if record.sheet_date else record.created_at.date().isoformat()
    slug = re.sub(r"[^a-z0-9]+", "-", type_def.short_label.lower()).strip("-")
    return f"snapsheet-{slug}-{day}-{str(record.id)[:8]}.xlsx"
