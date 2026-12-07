"""Restaurant tip split checks."""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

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
    fmt_plain,
    header_ref,
    is_number,
    money_str,
    parse_number,
    q2,
    row_ref,
    summary_item,
)

TOTAL_TITLE = "Shares add up to the tip pool"
HOURS_TITLE = "Shares match the hours worked"
QUESTION = "Were tips split by hours?"


def allocate_cents(pool_cents: int, hours: list[Decimal]) -> list[int]:
    """Split whole cents by hours.

    Each share is rounded down to the cent, then the leftover cents go to the
    largest remainders. Ties go to the earlier row.
    """
    total = sum(hours, ZERO)
    if total <= 0:
        raise ValueError("Total hours must be above zero.")
    exact = [Fraction(pool_cents) * Fraction(h) / Fraction(total) for h in hours]
    floors = [value.numerator // value.denominator for value in exact]
    leftover = pool_cents - sum(floors)
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i] - floors[i]), i))
    for index in order[:leftover]:
        floors[index] += 1
    return floors


def check(data, options) -> dict:
    sheet = SheetView(data)
    rows = sheet.rows
    checks: list[Check] = []
    summary = []
    suggestions: dict = {}

    pool_ref = header_ref("total_tip_pool")
    pool = parse_number(sheet.h("total_tip_pool"))
    shares = [parse_number(sheet.cell(row, "paper_tip_share")) for row in rows]
    share_refs = [row_ref(sheet.rid(row), "paper_tip_share") for row in rows]

    def label(i: int) -> str:
        return sheet.label(i, rows[i], "staff_name")

    # 1. Shares add up to the pool.
    if not rows:
        checks.append(Check("tip_total", CANNOT_CHECK, TOTAL_TITLE, "There are no rows yet. Add a row for each person.", [pool_ref]))
    elif pool is None:
        checks.append(Check("tip_total", CANNOT_CHECK, TOTAL_TITLE, "The tip pool is blank, so the shares cannot be checked.", [pool_ref]))
    elif isinstance(pool, Invalid):
        checks.append(Check("tip_total", CANNOT_CHECK, TOTAL_TITLE, f"The tip pool ({pool.raw}) is not a number.", [pool_ref]))
    else:
        problems = [i for i, value in enumerate(shares) if not is_number(value)]
        if problems:
            first = problems[0]
            reason = "has no tip share" if shares[first] is None else "has a tip share that is not a number"
            who = and_more([label(i) for i in problems])
            verb = reason if len(problems) == 1 else reason.replace("has", "have", 1)
            checks.append(
                Check(
                    "tip_total",
                    CANNOT_CHECK,
                    TOTAL_TITLE,
                    f"{who} {verb}, so the total cannot be checked.",
                    [share_refs[i] for i in problems] + [pool_ref],
                )
            )
        else:
            total = sum(shares, ZERO)
            diff = total - pool
            summary.append(summary_item("Shares total", total, MONEY_UNIT))
            if abs(diff) <= TOTAL_MONEY_TOLERANCE:
                checks.append(
                    Check("tip_total", PASS, TOTAL_TITLE, f"Shares add up to {fmt_money(total)}, matching the tip pool.",
                          [pool_ref], pool, total, diff, MONEY_UNIT)
                )
            else:
                direction = "short" if diff < 0 else "over"
                checks.append(
                    Check(
                        "tip_total",
                        MISMATCH,
                        TOTAL_TITLE,
                        f"Shares add up to {fmt_money(total)}, but the tip pool is {fmt_money(pool)}. "
                        f"The shares are {fmt_money(abs(diff))} {direction}.",
                        [pool_ref, *share_refs],
                        pool,
                        total,
                        diff,
                        MONEY_UNIT,
                    )
                )
    if is_number(pool):
        summary.insert(0, summary_item("Tip pool", pool, MONEY_UNIT))

    # 2. Hours split, only after the user says tips were split by hours.
    answer = options.get("split_by_hours") if isinstance(options, dict) else None
    if answer not in (True, False):
        answer = None
    split_method = sheet.h("split_method")
    questions = [
        {
            "id": "split_by_hours",
            "text": QUESTION,
            "answer": answer,
            "hint": f"The sheet says: {split_method}" if split_method else None,
        }
    ]

    if answer is None:
        checks.append(Check("hours_split", CANNOT_CHECK, HOURS_TITLE, f'Answer "{QUESTION}" to run this check.'))
    elif answer:
        checks.extend(_hours_checks(sheet, rows, pool, shares, label, suggestions))

    return build_result(checks, questions=questions, suggestions=suggestions, summary=summary)


def _hours_checks(sheet, rows, pool, shares, label, suggestions) -> list[Check]:
    pool_ref = header_ref("total_tip_pool")
    if not rows:
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, "There are no rows yet.")]
    if not is_number(pool):
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, "The hours split needs a tip pool.", [pool_ref])]
    if pool < 0:
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, "The tip pool is below zero.", [pool_ref])]
    pool_cents = pool * 100
    if pool_cents != pool_cents.to_integral_value():
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, "The tip pool has a fraction of a cent.", [pool_ref])]

    hours = [parse_number(sheet.cell(row, "hours_worked")) for row in rows]
    hour_refs = [row_ref(sheet.rid(row), "hours_worked") for row in rows]
    blank = [i for i, h in enumerate(hours) if h is None]
    bad = [i for i, h in enumerate(hours) if isinstance(h, Invalid) or (is_number(h) and h < 0)]
    if blank or bad:
        problems = blank + bad
        if blank:
            message = f"{and_more([label(i) for i in blank])} {'has' if len(blank) == 1 else 'have'} no hours."
        else:
            message = f"{and_more([label(i) for i in bad])} {'has' if len(bad) == 1 else 'have'} hours that are not a valid number."
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, message, [hour_refs[i] for i in problems])]
    if sum(hours, ZERO) == 0:
        return [Check("hours_split", CANNOT_CHECK, HOURS_TITLE, "Total hours is zero, so tips cannot be split by hours.", hour_refs)]

    cents = allocate_cents(int(pool_cents), hours)
    calculated = [q2(Decimal(c) / 100) for c in cents]
    suggestions["calculated_shares"] = [
        {"row": sheet.rid(row), "value": money_str(calculated[i])} for i, row in enumerate(rows)
    ]

    checks: list[Check] = []
    for i, row in enumerate(rows):
        rid = sheet.rid(row)
        refs = [row_ref(rid, "paper_tip_share"), row_ref(rid, "hours_worked")]
        paper = shares[i]
        expected = calculated[i]
        if paper is None:
            checks.append(Check(f"hours_split:{rid}", CANNOT_CHECK, HOURS_TITLE,
                                f"{label(i)} has no tip share. By hours it would be {fmt_money(expected)}.",
                                refs, expected, None, None, MONEY_UNIT))
        elif isinstance(paper, Invalid):
            checks.append(Check(f"hours_split:{rid}", CANNOT_CHECK, HOURS_TITLE,
                                f"{label(i)} has a tip share that is not a number. By hours it would be {fmt_money(expected)}.",
                                refs, expected, None, None, MONEY_UNIT))
        else:
            diff = paper - expected
            if abs(diff) > ROW_MONEY_TOLERANCE:
                direction = "short" if diff < 0 else "over"
                checks.append(
                    Check(
                        f"hours_split:{rid}",
                        MISMATCH,
                        HOURS_TITLE,
                        f"{label(i)} worked {fmt_plain(hours[i])} h, so the share by hours is {fmt_money(expected)}. "
                        f"The paper says {fmt_money(paper)}, which is {fmt_money(abs(diff))} {direction}.",
                        refs,
                        expected,
                        paper,
                        diff,
                        MONEY_UNIT,
                    )
                )
    suggestions["differs"] = len(checks)
    if not checks:
        checks.append(Check("hours_split", PASS, HOURS_TITLE, "Every share matches the hours worked."))
    return checks
