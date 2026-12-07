"""Trades job sheet checks."""
from __future__ import annotations

from ..sheet_types import TRADE_CATEGORIES, normalize_category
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
    parse_number,
    q2,
    row_ref,
    summary_item,
)

LINE_TITLE = "Quantity times rate matches"
CATEGORY_TITLE = "Every line has a category"
GRAND_TITLE = "Category totals add up to the grand total"
TOTAL_FIELDS = {
    "labour": "paper_labour_total",
    "materials": "paper_materials_total",
    "expense": "paper_expenses_total",
}
NAMES = {"labour": "labour", "materials": "materials", "expense": "expenses"}


def check(data, options) -> dict:
    sheet = SheetView(data)
    rows = sheet.rows
    checks: list[Check] = []
    line_issues: list[Check] = []
    summary = []
    checked_lines = 0

    categories = []
    lines = []
    for i, row in enumerate(rows):
        rid = sheet.rid(row)
        label = sheet.label(i, row, "item_description")
        qty = parse_number(sheet.cell(row, "quantity_or_hours"))
        rate = parse_number(sheet.cell(row, "unit_rate"))
        line = parse_number(sheet.cell(row, "paper_line_total"))
        raw_category = sheet.cell(row, "category")
        category = normalize_category(raw_category)
        categories.append(category if category else (Invalid(raw_category) if raw_category else None))
        lines.append(line)
        refs = [row_ref(rid, "paper_line_total"), row_ref(rid, "quantity_or_hours"), row_ref(rid, "unit_rate")]

        if isinstance(qty, Invalid) or isinstance(rate, Invalid):
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has a quantity or rate that is not a number.", refs[1:]))
            continue
        if qty is None or rate is None:
            continue  # Lump sum line. Only checked when both exist.
        checked_lines += 1
        expected = q2(qty * rate)
        if line is None:
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has no line total. {fmt_plain(qty)} x {fmt_money(rate)} is {fmt_money(expected)}.",
                                     refs, expected, None, None, MONEY_UNIT))
        elif isinstance(line, Invalid):
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has a line total that is not a number.", refs))
        else:
            diff = line - expected
            if abs(diff) > ROW_MONEY_TOLERANCE:
                line_issues.append(Check(f"line:{rid}", MISMATCH, LINE_TITLE,
                                         f"{label}: {fmt_plain(qty)} x {fmt_money(rate)} = {fmt_money(expected)}, "
                                         f"but the paper says {fmt_money(line)}.",
                                         refs, expected, line, diff, MONEY_UNIT))

    if not rows:
        checks.append(Check("rows_present", CANNOT_CHECK, LINE_TITLE, "There are no lines yet."))
    elif line_issues:
        checks.extend(line_issues)
    elif checked_lines:
        checks.append(Check("line_math", PASS, LINE_TITLE, "Every line with a quantity and rate matches its line total."))

    bad_category = [i for i, c in enumerate(categories) if not isinstance(c, str)]
    if bad_category:
        first = bad_category[0]
        reason = "has no category" if categories[first] is None else "has a category that is not labour, materials or expense"
        who = and_more([sheet.label(i, rows[i], "item_description") for i in bad_category])
        checks.append(Check("categories", CANNOT_CHECK, CATEGORY_TITLE,
                            f"{who} {reason if len(bad_category) == 1 else reason.replace('has', 'have', 1)}, "
                            "so category totals cannot be checked.",
                            [row_ref(sheet.rid(rows[i]), "category") for i in bad_category]))

    # Category totals. A category with no lines and a blank total counts as zero.
    parts: dict[str, object] = {}
    for category in TRADE_CATEGORIES:
        field_key = TOTAL_FIELDS[category]
        name = NAMES[category]
        title = f"{name.capitalize()} lines add up to the {name} total"
        ref = header_ref(field_key)
        paper = parse_number(sheet.h(field_key))
        members = [i for i, c in enumerate(categories) if c == category]

        if paper is None:
            if not members and not bad_category:
                parts[category] = ZERO
                continue
            parts[category] = None
            if members and not bad_category:
                checks.append(Check(f"category:{category}", CANNOT_CHECK, title,
                                    f"The {name} total is blank on the paper.", [ref]))
            continue
        if isinstance(paper, Invalid):
            parts[category] = None
            checks.append(Check(f"category:{category}", CANNOT_CHECK, title,
                                f"The {name} total ({paper.raw}) is not a number.", [ref]))
            continue
        parts[category] = paper
        if bad_category:
            continue
        member_lines = [lines[i] for i in members]
        if any(not is_number(value) for value in member_lines):
            checks.append(Check(f"category:{category}", CANNOT_CHECK, title,
                                f"Some {name} lines have no usable line total, so the {name} total cannot be checked.",
                                [ref] + [row_ref(sheet.rid(rows[i]), "paper_line_total") for i in members]))
            continue
        line_sum = sum(member_lines, ZERO)
        diff = paper - line_sum
        if abs(diff) <= TOTAL_MONEY_TOLERANCE:
            checks.append(Check(f"category:{category}", PASS, title,
                                f"{name.capitalize()} lines add up to {fmt_money(line_sum)}, matching the {name} total.",
                                [ref], line_sum, paper, diff, MONEY_UNIT))
        else:
            checks.append(Check(f"category:{category}", MISMATCH, title,
                                f"{name.capitalize()} lines add up to {fmt_money(line_sum)}, but the {name} total says {fmt_money(paper)}.",
                                [ref] + [row_ref(sheet.rid(rows[i]), "paper_line_total") for i in members],
                                line_sum, paper, diff, MONEY_UNIT))

    grand_ref = header_ref("paper_grand_total")
    grand = parse_number(sheet.h("paper_grand_total"))
    if grand is None:
        checks.append(Check("grand_total", CANNOT_CHECK, GRAND_TITLE, "The grand total is blank on the paper.", [grand_ref]))
    elif isinstance(grand, Invalid):
        checks.append(Check("grand_total", CANNOT_CHECK, GRAND_TITLE, f"The grand total ({grand.raw}) is not a number.", [grand_ref]))
    else:
        unknown = [c for c in TRADE_CATEGORIES if not is_number(parts.get(c))]
        if unknown:
            names = " and ".join(NAMES[c] for c in unknown)
            checks.append(Check("grand_total", CANNOT_CHECK, GRAND_TITLE,
                                f"The grand total cannot be checked until the {names} total{'s are' if len(unknown) > 1 else ' is'} known.",
                                [header_ref(TOTAL_FIELDS[c]) for c in unknown] + [grand_ref]))
        else:
            expected = sum((parts[c] for c in TRADE_CATEGORIES), ZERO)
            diff = grand - expected
            breakdown = (f"Labour {fmt_money(parts['labour'])} + materials {fmt_money(parts['materials'])} "
                         f"+ expenses {fmt_money(parts['expense'])} = {fmt_money(expected)}")
            if abs(diff) <= TOTAL_MONEY_TOLERANCE:
                checks.append(Check("grand_total", PASS, GRAND_TITLE, f"{breakdown}, matching the grand total.",
                                    [grand_ref], expected, grand, diff, MONEY_UNIT))
            else:
                direction = "over" if diff > 0 else "under"
                checks.append(Check("grand_total", MISMATCH, GRAND_TITLE,
                                    f"{breakdown}, but the grand total says {fmt_money(grand)}. "
                                    f"That is {fmt_money(abs(diff))} {direction}.",
                                    [grand_ref], expected, grand, diff, MONEY_UNIT))
        summary.append(summary_item("Grand total", grand, MONEY_UNIT))
    return build_result(checks, summary=summary)
