"""Shop cash count checks."""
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

LINE_TITLE = "Each line matches count times value"
COUNTED_TITLE = "Lines add up to the counted total"
EXPECTED_TITLE = "Expected cash can be worked out"
VARIANCE_TITLE = "Variance matches the paper"
EXPECTED_FIELDS = (
    ("opening_float", "Opening float"),
    ("cash_sales", "Cash sales"),
    ("cash_refunds", "Cash refunds"),
    ("cash_expenses", "Cash expenses"),
)


def describe_variance(variance) -> str:
    if variance == 0:
        return "balanced"
    return f"{fmt_money(abs(variance))} {'over' if variance > 0 else 'short'}"


def check(data, options) -> dict:
    sheet = SheetView(data)
    rows = sheet.rows
    checks: list[Check] = []
    line_issues: list[Check] = []
    summary = []

    computed = []
    rows_complete = True
    for i, row in enumerate(rows):
        rid = sheet.rid(row)
        label = sheet.label(i, row, "denomination_label")
        count = parse_number(sheet.cell(row, "count"))
        unit = parse_number(sheet.cell(row, "unit_value"))
        line = parse_number(sheet.cell(row, "paper_line_total"))
        refs = [row_ref(rid, "paper_line_total"), row_ref(rid, "count"), row_ref(rid, "unit_value")]

        if count is None or unit is None:
            rows_complete = False
            missing = "count" if count is None else "value each"
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE, f"{label} has no {missing}.",
                                     [row_ref(rid, "count" if count is None else "unit_value")]))
            continue
        if isinstance(count, Invalid) or isinstance(unit, Invalid) or count < 0 or unit < 0:
            rows_complete = False
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has a count or value that is not a valid number.", refs[1:]))
            continue
        value = count * unit
        computed.append(value)
        if line is None:
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has no line total on paper. {fmt_plain(count)} x {fmt_money(unit)} is {fmt_money(value)}.",
                                     refs, q2(value), None, None, MONEY_UNIT))
        elif isinstance(line, Invalid):
            line_issues.append(Check(f"line:{rid}", CANNOT_CHECK, LINE_TITLE,
                                     f"{label} has a line total that is not a number.", refs))
        else:
            diff = line - q2(value)
            if abs(diff) > ROW_MONEY_TOLERANCE:
                line_issues.append(Check(f"line:{rid}", MISMATCH, LINE_TITLE,
                                         f"{label}: {fmt_plain(count)} x {fmt_money(unit)} = {fmt_money(value)}, "
                                         f"but the paper says {fmt_money(line)}.",
                                         refs, q2(value), line, diff, MONEY_UNIT))

    if rows:
        if line_issues:
            checks.extend(line_issues)
        else:
            checks.append(Check("lines", PASS, LINE_TITLE, "Every line matches count times value."))

    counted_ref = header_ref("paper_counted_total")
    paper_counted = parse_number(sheet.h("paper_counted_total"))
    counted = None
    if rows:
        if rows_complete:
            counted = sum(computed, ZERO)
            if paper_counted is None:
                checks.append(Check("counted_total", CANNOT_CHECK, COUNTED_TITLE,
                                    f"No counted total on the paper. The lines add up to {fmt_money(counted)}.",
                                    [counted_ref], counted, None, None, MONEY_UNIT))
            elif isinstance(paper_counted, Invalid):
                checks.append(Check("counted_total", CANNOT_CHECK, COUNTED_TITLE,
                                    f"The counted total ({paper_counted.raw}) is not a number.", [counted_ref]))
            else:
                diff = paper_counted - counted
                if abs(diff) <= TOTAL_MONEY_TOLERANCE:
                    checks.append(Check("counted_total", PASS, COUNTED_TITLE,
                                        f"Lines add up to {fmt_money(counted)}, matching the counted total.",
                                        [counted_ref], counted, paper_counted, diff, MONEY_UNIT))
                else:
                    checks.append(Check("counted_total", MISMATCH, COUNTED_TITLE,
                                        f"Lines add up to {fmt_money(counted)}, but the counted total says {fmt_money(paper_counted)}.",
                                        [counted_ref], counted, paper_counted, diff, MONEY_UNIT))
        else:
            checks.append(Check("counted_total", CANNOT_CHECK, COUNTED_TITLE,
                                "Some lines are missing a count or value, so the counted total cannot be worked out."))
    elif is_number(paper_counted):
        counted = paper_counted  # No lines: use the counted total written on the sheet.
    else:
        checks.append(Check("counted_total", CANNOT_CHECK, COUNTED_TITLE,
                            "There are no lines and no counted total.", [counted_ref]))

    values = {}
    problems = []
    for key, name in EXPECTED_FIELDS:
        value = parse_number(sheet.h(key))
        if value is None:
            problems.append((key, f"{name} is blank. Enter 0 if there was none."))
        elif isinstance(value, Invalid):
            problems.append((key, f"{name} ({value.raw}) is not a number."))
        else:
            values[key] = value
    expected = None
    if problems:
        checks.append(Check("expected_cash", CANNOT_CHECK, EXPECTED_TITLE, problems[0][1],
                            [header_ref(key) for key, _ in problems]))
    else:
        expected = values["opening_float"] + values["cash_sales"] - values["cash_refunds"] - values["cash_expenses"]
        summary.append(summary_item("Expected cash", expected, MONEY_UNIT))
    if counted is not None:
        summary.append(summary_item("Counted cash", counted, MONEY_UNIT))

    variance_ref = header_ref("paper_variance")
    if expected is not None and counted is not None:
        variance = counted - expected
        verdict = describe_variance(variance)
        summary.append(summary_item("Variance", variance, MONEY_UNIT, verdict.capitalize()))
        paper_variance = parse_number(sheet.h("paper_variance"))
        if paper_variance is None:
            checks.append(Check("variance", CANNOT_CHECK, VARIANCE_TITLE,
                                f"No variance on the paper. Worked out: the till is {verdict}.",
                                [variance_ref], variance, None, None, MONEY_UNIT))
        elif isinstance(paper_variance, Invalid):
            checks.append(Check("variance", CANNOT_CHECK, VARIANCE_TITLE,
                                f"The variance ({paper_variance.raw}) is not a number. Use a minus sign when short, like -5.00.",
                                [variance_ref]))
        else:
            diff = paper_variance - variance
            if abs(diff) <= TOTAL_MONEY_TOLERANCE:
                checks.append(Check("variance", PASS, VARIANCE_TITLE, f"Variance matches. The till is {verdict}.",
                                    [variance_ref], variance, paper_variance, diff, MONEY_UNIT))
            else:
                checks.append(Check("variance", MISMATCH, VARIANCE_TITLE,
                                    f"Expected {fmt_money(expected)} and counted {fmt_money(counted)}, so the till is {verdict} "
                                    f"({fmt_money(variance)}). The paper says {fmt_money(paper_variance)}.",
                                    [variance_ref], variance, paper_variance, diff, MONEY_UNIT))
    else:
        checks.append(Check("variance", CANNOT_CHECK, VARIANCE_TITLE,
                            "The variance needs the expected cash and the counted total first.", [variance_ref]))
    return build_result(checks, summary=summary)
