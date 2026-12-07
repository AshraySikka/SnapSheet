"""Sample sheets: a generated photo plus matching data, with no API call.

Each sample has one low-confidence cell and one math mismatch, so the review
screen has something real to show.
"""
from __future__ import annotations

import io
import random
from datetime import date

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .sheet_types import CASH_COUNT, SALON, TIMESHEET, TIP_SPLIT, TRADES, SheetTypeDef

BUSINESS_NAMES = {
    TIP_SPLIT: "Harbour Street Kitchen",
    SALON: "Studio Nine Hair",
    TIMESHEET: "Brightway Cleaning",
    TRADES: "Northline Renovations",
    CASH_COUNT: "Corner Market",
}


def _c(value, confidence="high", note=None):
    return {"value": value, "confidence": confidence, "note": note}


def sample_extraction(sheet_type: str, day: date) -> dict:
    d = day.isoformat()
    if sheet_type == TIP_SPLIT:
        header = {"sheet_date": _c(d), "total_tip_pool": _c("200.00"), "split_method": _c("By hours"), "notes": _c(None)}
        rows = [
            {"staff_name": _c("John"), "hours_worked": _c("8"), "paper_tip_share": _c("80.00")},
            {"staff_name": _c("Sarah"), "hours_worked": _c("6"), "paper_tip_share": _c("55.00", "low", "Smudged. Hard to read.")},
            {"staff_name": _c("Mike"), "hours_worked": _c("6"), "paper_tip_share": _c("60.00")},
        ]
    elif sheet_type == SALON:
        header = {"sheet_date": _c(d), "paper_grand_total": _c("260.00"), "notes": _c(None)}
        rows = [
            {"staff_name": _c("Ana"), "service_description": _c("Cut and blow dry"), "service_amount": _c("65.00"),
             "tip_amount": _c("10.00"), "extra_charge": _c(None), "paper_row_total": _c("75.00")},
            {"staff_name": _c("Ben"), "service_description": _c("Full colour"), "service_amount": _c("120.00"),
             "tip_amount": _c("20.00"), "extra_charge": _c("15.00"), "paper_row_total": _c("150.00")},
            {"staff_name": _c("Ana"), "service_description": _c("Kids cut"), "service_amount": _c("30.00"),
             "tip_amount": _c("5.00", "low", "Could be 5 or 8."), "extra_charge": _c(None), "paper_row_total": _c("35.00")},
        ]
    elif sheet_type == TIMESHEET:
        header = {"sheet_date": _c(d), "paper_total_hours": _c("19.00"), "notes": _c(None)}
        rows = [
            {"staff_name": _c("Maria"), "job_location": _c("Office, King St"), "start_time": _c("09:00"),
             "end_time": _c("17:00"), "break_minutes": _c("30"), "paper_hours": _c("7.50")},
            {"staff_name": _c("Dev"), "job_location": _c("Clinic, Queen St"), "start_time": _c("22:00"),
             "end_time": _c("06:00"), "break_minutes": _c("30"), "paper_hours": _c("7.50")},
            {"staff_name": _c("Lena"), "job_location": _c("Condo lobby"), "start_time": _c("08:00"),
             "end_time": _c("12:30", "low", "Could be 12:00 or 12:30."), "break_minutes": _c("0"), "paper_hours": _c("4.00")},
        ]
    elif sheet_type == TRADES:
        header = {
            "sheet_date": _c(d), "job_number": _c("J-1042"), "client_or_job_name": _c("Patel kitchen"),
            "paper_labour_total": _c("250.00"), "paper_materials_total": _c("120.00"),
            "paper_expenses_total": _c("30.00"), "paper_grand_total": _c("410.00"), "notes": _c(None),
        }
        rows = [
            {"item_description": _c("Install cabinets"), "category": _c("labour"), "quantity_or_hours": _c("5"),
             "unit_rate": _c("50.00"), "paper_line_total": _c("250.00")},
            {"item_description": _c("Hinges and screws"), "category": _c("materials"), "quantity_or_hours": _c(None),
             "unit_rate": _c(None), "paper_line_total": _c("120.00")},
            {"item_description": _c("Parking"), "category": _c("expense"), "quantity_or_hours": _c(None),
             "unit_rate": _c(None), "paper_line_total": _c("30.00", "low", "Smudged. Could be 30 or 38.")},
        ]
    elif sheet_type == CASH_COUNT:
        header = {
            "sheet_date": _c(d), "opening_float": _c("200.00"), "cash_sales": _c("500.00"), "cash_refunds": _c("50.00"),
            "cash_expenses": _c("25.00"), "paper_counted_total": _c("620.00"), "paper_variance": _c("-5.00"), "notes": _c(None),
        }
        rows = [
            {"denomination_label": _c("$100"), "count": _c("4"), "unit_value": _c("100.00"), "paper_line_total": _c("400.00")},
            {"denomination_label": _c("$20"), "count": _c("8"), "unit_value": _c("20.00"), "paper_line_total": _c("180.00")},
            {"denomination_label": _c("$10"), "count": _c("5"), "unit_value": _c("10.00"), "paper_line_total": _c("50.00")},
            {"denomination_label": _c("$5"), "count": _c("2", "low", "Could be 2 or 3."), "unit_value": _c("5.00"),
             "paper_line_total": _c("10.00")},
        ]
    else:
        raise ValueError(f"Unknown sheet type: {sheet_type}")
    return {"header": header, "rows": rows, "sheet_note": None}


INK = (28, 52, 135)
PRINT = (70, 74, 84)
RULE = (196, 214, 232)


def _font(size: int):
    return ImageFont.load_default(size=size)


def _ink(canvas: Image.Image, xy, text: str, size: int, rng: random.Random, smudge: bool = False) -> None:
    """Draw a value like a pen would: slight tilt, uneven baseline."""
    font = _font(size)
    box = font.getbbox(text)
    w, h = box[2] + 12, box[3] + 12
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((6, 4), text, font=font, fill=INK + (235,))
    layer = layer.rotate(rng.uniform(-2.5, 2.5), resample=Image.Resampling.BICUBIC, expand=True)
    x, y = xy
    canvas.alpha_composite(layer, (int(x), int(y + rng.uniform(-3, 3))))
    if smudge:
        blot = Image.new("RGBA", (w + 40, h + 30), (0, 0, 0, 0))
        ImageDraw.Draw(blot).ellipse((8, 6, w + 30, h + 22), fill=(110, 110, 120, 110))
        blot = blot.filter(ImageFilter.GaussianBlur(9))
        canvas.alpha_composite(blot, (int(x) - 14, int(y) - 12))


def render_image(type_def: SheetTypeDef, extracted: dict) -> bytes:
    rng = random.Random(type_def.key)
    width, height = 1240, 1640
    paper = Image.new("RGBA", (width, height), (255, 253, 246, 255))
    draw = ImageDraw.Draw(paper)
    for y in range(150, height - 60, 46):
        draw.line((60, y, width - 60, y), fill=RULE, width=1)
    draw.line((120, 40, 120, height - 40), fill=(234, 170, 170), width=2)

    draw.text((150, 46), BUSINESS_NAMES.get(type_def.key, "Sample Business"), font=_font(30), fill=PRINT)
    draw.text((150, 88), type_def.label.upper(), font=_font(40), fill=(30, 34, 44))

    y = 170
    header = extracted["header"]
    fields = [f for f in type_def.header if header.get(f.key, {}).get("value")]
    for index, field in enumerate(fields):
        col = index % 2
        if col == 0 and index:
            y += 64
        x = 150 + col * 540
        draw.text((x, y), f"{field.label}:", font=_font(24), fill=PRINT)
        cell = header[field.key]
        _ink(paper, (x + 200, y - 10), cell["value"], 32, rng, smudge=cell["confidence"] == "low")
    y += 110

    columns = type_def.row
    left, right = 140, width - 70
    col_width = (right - left) / len(columns)
    draw.rectangle((left, y, right, y + 52), fill=(240, 237, 228))
    for i, field in enumerate(columns):
        draw.text((left + i * col_width + 10, y + 14), field.label, font=_font(21), fill=PRINT)
    y += 52
    row_height = 74
    for row in extracted["rows"]:
        for i, field in enumerate(columns):
            cell = row.get(field.key) or {}
            value = cell.get("value")
            if value:
                text = value if len(value) <= 18 else value[:17] + "."
                size = 28 if len(text) <= 9 else 22
                _ink(paper, (left + i * col_width + 8, y + 14), text, size, rng, smudge=cell.get("confidence") == "low")
        y += row_height
        draw.line((left, y, right, y), fill=(160, 160, 170), width=2)
    for i in range(len(columns) + 1):
        x = left + i * col_width
        draw.line((x, y - row_height * len(extracted["rows"]) - 52, x, y), fill=(160, 160, 170), width=2)

    # Trim unused paper so the sheet reads well on a phone screen.
    height = min(height, max(980, int(y) + 190))
    paper = paper.crop((0, 0, width, height))
    draw = ImageDraw.Draw(paper)
    draw.text((150, height - 80), "Sample sheet made by SnapSheet", font=_font(22), fill=(150, 150, 158))

    # Lay the paper on a desk with a small tilt and soft shadow, like a phone photo.
    desk = Image.new("RGBA", (width + 200, height + 220), (92, 98, 110, 255))
    shadow = Image.new("RGBA", desk.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle((110, 125, 110 + width, 125 + height), fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    desk.alpha_composite(shadow)
    tilted = paper.rotate(-1.2, resample=Image.Resampling.BICUBIC, expand=True)
    desk.alpha_composite(tilted, (100 - (tilted.width - width) // 2, 100 - (tilted.height - height) // 2))

    buffer = io.BytesIO()
    desk.convert("RGB").save(buffer, "JPEG", quality=88)
    return buffer.getvalue()
