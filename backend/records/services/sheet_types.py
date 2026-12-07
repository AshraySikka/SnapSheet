"""Sheet type definitions.

One place describes every sheet type: its fields, what kind of value each
field holds, which fields are required for approval, and short help text the
AI prompt uses. Validation, math checks, prompts and Excel all read from here.
"""
from __future__ import annotations

from dataclasses import dataclass

TEXT = "text"
DATE = "date"
MONEY = "money"
HOURS = "hours"
TIME = "time"
MINUTES = "minutes"
COUNT = "count"
QUANTITY = "quantity"
CATEGORY = "category"

NUMBER_KINDS = {MONEY, HOURS, MINUTES, COUNT, QUANTITY}
NON_NEGATIVE_KINDS = {HOURS, MINUTES, COUNT}

TIP_SPLIT = "restaurant_tip_split"
SALON = "salon_daily_services"
TIMESHEET = "cleaning_timesheet"
TRADES = "trades_job_sheet"
CASH_COUNT = "shop_cash_count"

TRADE_CATEGORIES = ("labour", "materials", "expense")

_MONEY_HELP = "Money as a plain number like 80.00, no currency symbol."


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    kind: str = TEXT
    ai_help: str = ""
    choices: tuple[str, ...] = ()
    total: bool = False

    def to_api(self) -> dict:
        data = {"key": self.key, "label": self.label, "kind": self.kind}
        if self.choices:
            data["choices"] = list(self.choices)
        if self.total:
            data["total"] = True
        return data


@dataclass(frozen=True)
class SheetTypeDef:
    key: str
    label: str
    short_label: str
    description: str
    ai_hint: str
    header: tuple[FieldDef, ...]
    row: tuple[FieldDef, ...]
    required_header: tuple[str, ...]
    required_row: tuple[str, ...]
    row_label_field: str
    key_total: str
    required_header_any: tuple[tuple[str, ...], ...] = ()

    def header_field(self, key: str) -> FieldDef | None:
        return next((f for f in self.header if f.key == key), None)

    def row_field(self, key: str) -> FieldDef | None:
        return next((f for f in self.row if f.key == key), None)

    @property
    def header_keys(self) -> list[str]:
        return [f.key for f in self.header]

    @property
    def row_keys(self) -> list[str]:
        return [f.key for f in self.row]

    def to_api(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "short_label": self.short_label,
            "description": self.description,
            "header": [f.to_api() for f in self.header],
            "row": [f.to_api() for f in self.row],
            "required_header": list(self.required_header),
            "required_header_any": [list(group) for group in self.required_header_any],
            "required_row": list(self.required_row),
            "row_label_field": self.row_label_field,
            "key_total": self.key_total,
        }


DATE_FIELD = FieldDef(
    "sheet_date", "Date", DATE, "Date written on the sheet, as YYYY-MM-DD."
)
NOTES_FIELD = FieldDef(
    "notes", "Notes", TEXT, "Notes written on the sheet that do not fit another field."
)

SHEET_TYPES: dict[str, SheetTypeDef] = {
    TIP_SPLIT: SheetTypeDef(
        key=TIP_SPLIT,
        label="Restaurant tip split",
        short_label="Tip split",
        description="Checks the shares add up to the tip pool, and the hours split if you used one.",
        ai_hint="An end-of-shift sheet that splits a pool of tips between staff.",
        header=(
            DATE_FIELD,
            FieldDef("total_tip_pool", "Tip pool", MONEY, "Total tips to split. " + _MONEY_HELP),
            FieldDef("split_method", "Split method", TEXT, "How the sheet says tips were split, for example 'by hours'. Copy the words."),
            NOTES_FIELD,
        ),
        row=(
            FieldDef("staff_name", "Name", TEXT, "Staff member name as written."),
            FieldDef("hours_worked", "Hours", HOURS, "Hours worked as a decimal number like 7.5.", total=True),
            FieldDef("paper_tip_share", "Tip share", MONEY, "Tip share written for this person. " + _MONEY_HELP, total=True),
        ),
        required_header=("sheet_date", "total_tip_pool"),
        required_row=("staff_name", "paper_tip_share"),
        row_label_field="staff_name",
        key_total="total_tip_pool",
    ),
    SALON: SheetTypeDef(
        key=SALON,
        label="Salon daily services",
        short_label="Salon day",
        description="Checks each row adds service, tip and extras, then the grand total.",
        ai_hint="A salon or barber daily log of services, tips and extra charges.",
        header=(
            DATE_FIELD,
            FieldDef("paper_grand_total", "Grand total", MONEY, "Grand total written on the sheet. " + _MONEY_HELP),
            NOTES_FIELD,
        ),
        row=(
            FieldDef("staff_name", "Staff", TEXT, "Staff member name as written."),
            FieldDef("service_description", "Service", TEXT, "Service as written, for example 'Cut and colour'."),
            FieldDef("service_amount", "Service $", MONEY, "Price of the service. " + _MONEY_HELP, total=True),
            FieldDef("tip_amount", "Tip", MONEY, "Tip for this service. " + _MONEY_HELP, total=True),
            FieldDef("extra_charge", "Extra", MONEY, "Extra charge such as products or add-ons. Leave empty if none written. " + _MONEY_HELP, total=True),
            FieldDef("paper_row_total", "Row total", MONEY, "Row total written on the sheet. " + _MONEY_HELP, total=True),
        ),
        required_header=("sheet_date",),
        required_row=("staff_name", "service_amount", "paper_row_total"),
        row_label_field="staff_name",
        key_total="paper_grand_total",
    ),
    TIMESHEET: SheetTypeDef(
        key=TIMESHEET,
        label="Cleaning timesheet",
        short_label="Timesheet",
        description="Works out hours from start, end and break, then checks the total.",
        ai_hint="A cleaning crew timesheet with start and end times per job.",
        header=(
            DATE_FIELD,
            FieldDef("paper_total_hours", "Total hours", HOURS, "Total hours written on the sheet, as a decimal number."),
            NOTES_FIELD,
        ),
        row=(
            FieldDef("staff_name", "Name", TEXT, "Staff member name as written."),
            FieldDef("job_location", "Job or location", TEXT, "Job, client or address as written."),
            FieldDef("start_time", "Start", TIME, "Start time in 24-hour HH:MM."),
            FieldDef("end_time", "End", TIME, "End time in 24-hour HH:MM."),
            FieldDef("break_minutes", "Break (min)", MINUTES, "Break length in whole minutes. Leave empty if blank."),
            FieldDef("paper_hours", "Hours", HOURS, "Hours written for this row, as a decimal number like 7.5.", total=True),
        ),
        required_header=("sheet_date",),
        required_row=("staff_name", "start_time", "end_time"),
        row_label_field="staff_name",
        key_total="paper_total_hours",
    ),
    TRADES: SheetTypeDef(
        key=TRADES,
        label="Trades job sheet",
        short_label="Job sheet",
        description="Checks quantity times rate, each category total and the grand total.",
        ai_hint="A tradesperson's job sheet with labour, materials and expense lines.",
        header=(
            DATE_FIELD,
            FieldDef("job_number", "Job number", TEXT, "Job or invoice number as written."),
            FieldDef("client_or_job_name", "Client or job", TEXT, "Client name or job name as written."),
            FieldDef("paper_labour_total", "Labour total", MONEY, "Labour total written on the sheet. " + _MONEY_HELP),
            FieldDef("paper_materials_total", "Materials total", MONEY, "Materials total written on the sheet. " + _MONEY_HELP),
            FieldDef("paper_expenses_total", "Expenses total", MONEY, "Expenses total written on the sheet. " + _MONEY_HELP),
            FieldDef("paper_grand_total", "Grand total", MONEY, "Grand total written on the sheet. " + _MONEY_HELP),
            NOTES_FIELD,
        ),
        row=(
            FieldDef("item_description", "Item", TEXT, "Line item as written."),
            FieldDef(
                "category",
                "Category",
                CATEGORY,
                "One of labour, materials or expense, based on the section or column the line is in.",
                choices=TRADE_CATEGORIES,
            ),
            FieldDef("quantity_or_hours", "Qty or hours", QUANTITY, "Quantity or hours as a number. Leave empty if not written."),
            FieldDef("unit_rate", "Rate", MONEY, "Price per unit or hourly rate. Leave empty if not written. " + _MONEY_HELP),
            FieldDef("paper_line_total", "Line total", MONEY, "Line total written on the sheet. " + _MONEY_HELP, total=True),
        ),
        required_header=("sheet_date",),
        required_header_any=(("job_number", "client_or_job_name"),),
        required_row=("item_description", "category", "paper_line_total"),
        row_label_field="item_description",
        key_total="paper_grand_total",
    ),
    CASH_COUNT: SheetTypeDef(
        key=CASH_COUNT,
        label="Shop cash count",
        short_label="Cash count",
        description="Checks each line and the counted total, then shows if the till is over or short.",
        ai_hint="An end-of-day till or cash drawer count with notes and coins.",
        header=(
            DATE_FIELD,
            FieldDef("opening_float", "Opening float", MONEY, "Cash in the till at opening. " + _MONEY_HELP),
            FieldDef("cash_sales", "Cash sales", MONEY, "Cash sales for the day. " + _MONEY_HELP),
            FieldDef("cash_refunds", "Cash refunds", MONEY, "Cash refunds paid out. " + _MONEY_HELP),
            FieldDef("cash_expenses", "Cash expenses", MONEY, "Cash paid out for expenses. " + _MONEY_HELP),
            FieldDef("paper_counted_total", "Counted total", MONEY, "Counted total written on the sheet. " + _MONEY_HELP),
            FieldDef(
                "paper_variance",
                "Variance",
                MONEY,
                "Over or short amount written on the sheet, as a signed number: negative when short, for example -5.00.",
            ),
            NOTES_FIELD,
        ),
        row=(
            FieldDef("denomination_label", "Denomination", TEXT, "Note or coin as written, for example '$20' or 'Quarters'."),
            FieldDef("count", "Count", COUNT, "How many notes, coins or rolls were counted."),
            FieldDef(
                "unit_value",
                "Value each",
                MONEY,
                "Face value of one note, coin or roll, as written or as shown by the label (a '$20' line means 20.00). " + _MONEY_HELP,
            ),
            FieldDef("paper_line_total", "Line total", MONEY, "Line total written on the sheet. Leave empty if not written. " + _MONEY_HELP, total=True),
        ),
        required_header=("sheet_date",),
        required_row=("denomination_label", "count", "unit_value"),
        row_label_field="denomination_label",
        key_total="paper_counted_total",
    ),
}


def get_type(key: str) -> SheetTypeDef:
    try:
        return SHEET_TYPES[key]
    except KeyError as exc:
        raise ValueError(f"Unknown sheet type: {key}") from exc


def normalize_category(raw: str | None) -> str | None:
    if not raw:
        return None
    aliases = {
        "labour": "labour",
        "labor": "labour",
        "material": "materials",
        "materials": "materials",
        "expense": "expense",
        "expenses": "expense",
    }
    return aliases.get(raw.strip().lower())
