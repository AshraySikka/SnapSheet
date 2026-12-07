"""Salon daily services checks."""
from __future__ import annotations

from .common import (
    CANNOT_CHECK,
    MISMATCH,
    MONEY_UNIT,
    PASS,
    ROW_MONEY_TOLERANCE,
    TOTAL_MONEY_TOLERANCE,
    ZERO,
    Check,
    Invalid,
    SheetView,
    and_more,
    build_result,
    fmt_money,
    header_ref,
    is_number,
    parse_number,
    row_ref,
    summary_item,
)

ROW_TITLE = "Each row adds up"
TOTAL_TITLE = "Rows add up to the grand total"


def check(data, options) -> dict:
    sheet = SheetView(data)
    rows = sheet.rows
    checks: list[Check] = []
    row_issues: list[Check] = []
    summary = []

    paper_totals = []
    totals_missing: list[int] = []

    for i, row in enumerate(rows):
        rid = sheet.rid(row)
        label = sheet.label(i, row, "staff_name")
        service = parse_number(sheet.cell(row, "service_amount"))
        tip = parse_number(sheet.cell(row, "tip_amount"))
        extra = parse_number(sheet.cell(row, "extra_charge"))
        total = parse_number(sheet.cell(row, "paper_row_total"))
        refs = [row_ref(rid, key) for key in ("paper_row_total", "service_amount", "tip_amount", "extra_charge")]

        if is_number(total):
            paper_totals.append(total)
        else:
            totals_missing.append(i)

        invalid = [
            name
            for name, value in (("service amount", service), ("tip", tip), ("extra charge", extra), ("row total", total))
            if isinstance(value, Invalid)
        ]
        if invalid:
            row_issues.append(Check(f"row_total:{rid}", CANNOT_CHECK, ROW_TITLE,
                                    f"{label}: the {' and '.join(invalid)} is not a number.", refs))
            continue
        if service is None:
            row_issues.append(Check(f"row_total:{rid}", CANNOT_CHECK, ROW_TITLE,
                                    f"{label} has no service amount.", [row_ref(rid, "service_amount")]))
            continue
        if tip is None:
            row_issues.append(Check(f"row_total:{rid}", CANNOT_CHECK, ROW_TITLE,
                                    f"{label} has no tip. Enter 0 if there was none.", [row_ref(rid, "tip_amount")]))
            continue
        # Only the extra charge may be blank, and then it counts as zero.
        extra_value = extra if is_number(extra) else ZERO
        expected = service + tip + extra_value
        if total is None:
            row_issues.append(Check(f"row_total:{rid}", CANNOT_CHECK, ROW_TITLE,
                                    f"{label} has no row total on paper. It would be {fmt_money(expected)}.",
                                    [row_ref(rid, "paper_row_total")], expected, None, None, MONEY_UNIT))
            continue
        diff = total - expected
        if abs(diff) > ROW_MONEY_TOLERANCE:
            parts = f"{fmt_money(service)} + {fmt_money(tip)} tip"
            if is_number(extra):
                parts += f" + {fmt_money(extra)} extra"
            row_issues.append(
                Check(
                    f"row_total:{rid}",
                    MISMATCH,
                    ROW_TITLE,
                    f"{label}: {parts} = {fmt_money(expected)}, but the paper says {fmt_money(total)}.",
                    refs,
                    expected,
                    total,
                    diff,
                    MONEY_UNIT,
                )
            )

    if not rows:
        checks.append(Check("rows_present", CANNOT_CHECK, ROW_TITLE, "There are no rows yet."))
    elif row_issues:
        checks.extend(row_issues)
    else:
        checks.append(Check("row_totals", PASS, ROW_TITLE, "Every row total matches service plus tip plus extra."))

    grand_ref = header_ref("paper_grand_total")
    grand = parse_number(sheet.h("paper_grand_total"))
    if rows:
        if grand is None:
            checks.append(Check("grand_total", CANNOT_CHECK, TOTAL_TITLE, "The grand total is blank on the paper.", [grand_ref]))
        elif isinstance(grand, Invalid):
            checks.append(Check("grand_total", CANNOT_CHECK, TOTAL_TITLE, f"The grand total ({grand.raw}) is not a number.", [grand_ref]))
        elif totals_missing:
            who = and_more([sheet.label(i, rows[i], "staff_name") for i in totals_missing])
            checks.append(Check("grand_total", CANNOT_CHECK, TOTAL_TITLE,
                                f"{who} {'has' if len(totals_missing) == 1 else 'have'} no usable row total, so the grand total cannot be checked.",
                                [row_ref(sheet.rid(rows[i]), "paper_row_total") for i in totals_missing] + [grand_ref]))
        else:
            row_sum = sum(paper_totals, ZERO)
            diff = grand - row_sum
            summary.append(summary_item("Row totals", row_sum, MONEY_UNIT))
            if abs(diff) <= TOTAL_MONEY_TOLERANCE:
                checks.append(Check("grand_total", PASS, TOTAL_TITLE, f"Row totals add up to {fmt_money(row_sum)}, matching the grand total.",
                                    [grand_ref], row_sum, grand, diff, MONEY_UNIT))
            else:
                checks.append(Check("grand_total", MISMATCH, TOTAL_TITLE,
                                    f"Row totals add up to {fmt_money(row_sum)}, but the grand total says {fmt_money(grand)}. "
                                    f"That is a {fmt_money(abs(diff))} difference.",
                                    [grand_ref], row_sum, grand, diff, MONEY_UNIT))
    if is_number(grand):
        summary.insert(0, summary_item("Grand total", grand, MONEY_UNIT))
    return build_result(checks, summary=summary)
