"""Cleaning timesheet checks."""
from __future__ import annotations

from decimal import Decimal

from .common import (
    CANNOT_CHECK,
    HOURS_TOLERANCE,
    HOURS_UNIT,
    MISMATCH,
    PASS,
    WARNING,
    ZERO,
    Check,
    Invalid,
    SheetView,
    and_more,
    build_result,
    fmt_hours,
    fmt_plain,
    fmt_time,
    header_ref,
    is_number,
    parse_number,
    parse_time,
    q2,
    row_ref,
    summary_item,
)

ROW_TITLE = "Hours match start, end and break"
TOTAL_TITLE = "Row hours add up to the total"
LONG_SHIFT_MINUTES = 16 * 60


def worked_hours(start: int, end: int, break_minutes: Decimal) -> tuple[Decimal, bool]:
    """Hours between start and end minus the break. Overnight when end < start."""
    shift = end - start
    overnight = shift < 0
    if overnight:
        shift += 24 * 60
    return q2((Decimal(shift) - break_minutes) / Decimal(60)), overnight


def check(data, options) -> dict:
    sheet = SheetView(data)
    rows = sheet.rows
    checks: list[Check] = []
    issues: list[Check] = []
    warnings: list[Check] = []
    summary = []

    paper_values = []
    paper_missing: list[int] = []
    worked_total = ZERO
    worked_complete = bool(rows)

    for i, row in enumerate(rows):
        rid = sheet.rid(row)
        label = sheet.label(i, row, "staff_name")
        start = parse_time(sheet.cell(row, "start_time"))
        end = parse_time(sheet.cell(row, "end_time"))
        brk = parse_number(sheet.cell(row, "break_minutes"))
        paper = parse_number(sheet.cell(row, "paper_hours"))
        refs = {key: row_ref(rid, key) for key in ("start_time", "end_time", "break_minutes", "paper_hours")}

        if is_number(paper):
            paper_values.append(paper)
        else:
            paper_missing.append(i)

        if start is None or end is None:
            which = "start or end time" if start is None and end is None else ("start time" if start is None else "end time")
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE, f"{label} has no {which}.",
                                [refs["start_time" if start is None else "end_time"]]))
            worked_complete = False
            continue
        bad_times = [(key, value) for key, value in (("start_time", start), ("end_time", end)) if isinstance(value, Invalid)]
        if bad_times:
            key, value = bad_times[0]
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE,
                                f"{label}: {value.raw} is not a 24-hour time like 17:30.", [refs[key]]))
            worked_complete = False
            continue
        if start == end:
            warnings.append(Check(f"same_time:{rid}", WARNING, "Start and end look right",
                                  f"{label} starts and ends at {fmt_time(start)}. Check the times.",
                                  [refs["start_time"], refs["end_time"]]))
            worked_complete = False
            continue

        shift = end - start
        if shift < 0:
            shift += 24 * 60
            warnings.append(Check(f"overnight:{rid}", WARNING, "Overnight shift",
                                  f"{label} ends the next day ({fmt_time(start)} to {fmt_time(end)}). "
                                  "Confirm this was an overnight shift.",
                                  [refs["end_time"]]))
        if shift > LONG_SHIFT_MINUTES:
            warnings.append(Check(f"long_shift:{rid}", WARNING, "Shift length looks right",
                                  f"{label} has a shift of {fmt_hours(Decimal(shift) / 60)}, over 16 hours. Check the times.",
                                  [refs["start_time"], refs["end_time"]]))

        if brk is None:
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE,
                                f"{label} has no break written. Enter 0 if there was no break.", [refs["break_minutes"]]))
            worked_complete = False
            continue
        if isinstance(brk, Invalid) or brk < 0:
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE,
                                f"{label} has a break that is not a valid number of minutes.", [refs["break_minutes"]]))
            worked_complete = False
            continue
        if brk > shift:
            issues.append(Check(f"row_hours:{rid}", MISMATCH, ROW_TITLE,
                                f"{label}: the {fmt_plain(brk)} min break is longer than the {fmt_hours(Decimal(shift) / 60)} shift.",
                                [refs["break_minutes"], refs["start_time"], refs["end_time"]]))
            worked_complete = False
            continue

        hours, _ = worked_hours(start, end, brk)
        worked_total += hours
        if paper is None:
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE,
                                f"{label} has no hours on paper. Start, end and break give {fmt_hours(hours)}.",
                                [refs["paper_hours"]], hours, None, None, HOURS_UNIT))
            continue
        if isinstance(paper, Invalid):
            issues.append(Check(f"row_hours:{rid}", CANNOT_CHECK, ROW_TITLE,
                                f"{label} has hours on paper that are not a number. Start, end and break give {fmt_hours(hours)}.",
                                [refs["paper_hours"]], hours, None, None, HOURS_UNIT))
            continue
        diff = paper - hours
        if abs(diff) > HOURS_TOLERANCE:
            issues.append(
                Check(
                    f"row_hours:{rid}",
                    MISMATCH,
                    ROW_TITLE,
                    f"{label}: {fmt_time(start)} to {fmt_time(end)} less a {fmt_plain(brk)} min break is "
                    f"{fmt_hours(hours)}, but the paper says {fmt_hours(paper)}.",
                    [refs["paper_hours"], refs["start_time"], refs["end_time"], refs["break_minutes"]],
                    hours,
                    paper,
                    diff,
                    HOURS_UNIT,
                )
            )

    if not rows:
        checks.append(Check("rows_present", CANNOT_CHECK, ROW_TITLE, "There are no rows yet."))
    elif issues:
        checks.extend(issues)
    else:
        checks.append(Check("row_hours", PASS, ROW_TITLE, "Hours on paper match start, end and break."))
    checks.extend(warnings)

    total_ref = header_ref("paper_total_hours")
    total = parse_number(sheet.h("paper_total_hours"))
    if rows:
        if total is None:
            checks.append(Check("total_hours", CANNOT_CHECK, TOTAL_TITLE, "The total hours is blank on the paper.", [total_ref]))
        elif isinstance(total, Invalid):
            checks.append(Check("total_hours", CANNOT_CHECK, TOTAL_TITLE, f"The total hours ({total.raw}) is not a number.", [total_ref]))
        elif paper_missing:
            who = and_more([sheet.label(i, rows[i], "staff_name") for i in paper_missing])
            checks.append(Check("total_hours", CANNOT_CHECK, TOTAL_TITLE,
                                f"{who} {'has' if len(paper_missing) == 1 else 'have'} no usable hours on paper, so the total cannot be checked.",
                                [row_ref(sheet.rid(rows[i]), "paper_hours") for i in paper_missing] + [total_ref]))
        else:
            row_sum = sum(paper_values, ZERO)
            diff = total - row_sum
            if abs(diff) <= HOURS_TOLERANCE:
                checks.append(Check("total_hours", PASS, TOTAL_TITLE, f"Row hours add up to {fmt_hours(row_sum)}, matching the total.",
                                    [total_ref], row_sum, total, diff, HOURS_UNIT))
            else:
                checks.append(Check("total_hours", MISMATCH, TOTAL_TITLE,
                                    f"Row hours add up to {fmt_hours(row_sum)}, but the total says {fmt_hours(total)}.",
                                    [total_ref], row_sum, total, diff, HOURS_UNIT))
    if is_number(total):
        summary.append(summary_item("Total hours on paper", total, HOURS_UNIT))
    if worked_complete:
        summary.append(summary_item("Hours worked out", worked_total, HOURS_UNIT))
    return build_result(checks, summary=summary)
