"""Math checks for every sheet type. Python only, Decimal only."""
from __future__ import annotations

from ..sheet_types import CASH_COUNT, SALON, TIMESHEET, TIP_SPLIT, TRADES
from . import cash_count, salon, timesheet, tip_split, trades

_CHECKERS = {
    TIP_SPLIT: tip_split.check,
    SALON: salon.check,
    TIMESHEET: timesheet.check,
    TRADES: trades.check,
    CASH_COUNT: cash_count.check,
}


def run_checks(sheet_type: str, data: dict, options: dict | None = None) -> dict:
    """Run every check for a sheet. Never changes the data."""
    try:
        checker = _CHECKERS[sheet_type]
    except KeyError as exc:
        raise ValueError(f"Unknown sheet type: {sheet_type}") from exc
    return checker(data, options or {})
