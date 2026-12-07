"""Math engine tests. Every worked example from the spec is here."""
import copy
import unittest
from decimal import Decimal

from records.services.math_engine import run_checks
from records.services.math_engine.common import parse_number, parse_time
from records.services.math_engine.timesheet import worked_hours
from records.services.math_engine.tip_split import allocate_cents


def cell(value, confidence="high"):
    return {"value": value, "confidence": confidence, "note": "", "verified": False}


def sheet(header, rows):
    return {
        "header": {key: cell(value) for key, value in header.items()},
        "rows": [{"id": f"r{i}", "cells": {k: cell(v) for k, v in row.items()}} for i, row in enumerate(rows)],
    }


def find(result, check_id):
    matches = [c for c in result["checks"] if c["id"] == check_id]
    if not matches:
        raise AssertionError(f"No check {check_id} in {[c['id'] for c in result['checks']]}")
    return matches[0]


def ids_with(result, status):
    return [c["id"] for c in result["checks"] if c["status"] == status]


def walk(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)
    else:
        yield value


TIP_SAMPLE = sheet(
    {"sheet_date": "2026-11-28", "total_tip_pool": "200.00", "split_method": "by hours"},
    [
        {"staff_name": "John", "hours_worked": "8", "paper_tip_share": "80.00"},
        {"staff_name": "Sarah", "hours_worked": "6", "paper_tip_share": "55.00"},
        {"staff_name": "Mike", "hours_worked": "6", "paper_tip_share": "60.00"},
    ],
)


class AllocationTests(unittest.TestCase):
    def test_200_over_8_6_6(self):
        cents = allocate_cents(20000, [Decimal(8), Decimal(6), Decimal(6)])
        self.assertEqual(cents, [8000, 6000, 6000])

    def test_100_over_1_1_1(self):
        cents = allocate_cents(10000, [Decimal(1), Decimal(1), Decimal(1)])
        self.assertEqual(cents, [3334, 3333, 3333])

    def test_ties_go_to_earlier_rows(self):
        self.assertEqual(allocate_cents(5, [Decimal(1)] * 4), [2, 1, 1, 1])
        self.assertEqual(allocate_cents(2, [Decimal(1)] * 3), [1, 1, 0])

    def test_largest_remainder_wins_over_row_order(self):
        # Exact shares 0.30, 0.70 of 1 cent: the 0.70 remainder gets the cent.
        self.assertEqual(allocate_cents(1, [Decimal(3), Decimal(7)]), [0, 1])

    def test_always_sums_to_pool(self):
        for pool in (1, 99, 10001, 123457):
            hours = [Decimal("7.25"), Decimal("3.5"), Decimal("0.75"), Decimal("11")]
            self.assertEqual(sum(allocate_cents(pool, hours)), pool)

    def test_zero_hours_rejected(self):
        with self.assertRaises(ValueError):
            allocate_cents(100, [Decimal(0), Decimal(0)])


class TipSplitTests(unittest.TestCase):
    def test_sample_is_five_dollars_short(self):
        result = run_checks("restaurant_tip_split", TIP_SAMPLE, {})
        total = find(result, "tip_total")
        self.assertEqual(total["status"], "mismatch")
        self.assertEqual(total["expected"], "200.00")
        self.assertEqual(total["paper"], "195.00")
        self.assertEqual(total["difference"], "-5.00")
        self.assertIn("$5.00 short", total["message"])

    def test_hours_check_waits_for_the_question(self):
        result = run_checks("restaurant_tip_split", TIP_SAMPLE, {})
        self.assertEqual(find(result, "hours_split")["status"], "cannot_check")
        self.assertIsNone(result["questions"][0]["answer"])
        self.assertEqual(result["questions"][0]["hint"], "The sheet says: by hours")

    def test_no_hours_check_when_not_split_by_hours(self):
        result = run_checks("restaurant_tip_split", TIP_SAMPLE, {"split_by_hours": False})
        self.assertFalse([c for c in result["checks"] if c["id"].startswith("hours_split")])

    def test_hours_check_after_yes(self):
        result = run_checks("restaurant_tip_split", TIP_SAMPLE, {"split_by_hours": True})
        sarah = find(result, "hours_split:r1")
        self.assertEqual(sarah["status"], "mismatch")
        self.assertEqual(sarah["expected"], "60.00")
        self.assertEqual(sarah["paper"], "55.00")
        shares = [s["value"] for s in result["suggestions"]["calculated_shares"]]
        self.assertEqual(shares, ["80.00", "60.00", "60.00"])
        self.assertEqual(result["suggestions"]["differs"], 1)

    def test_200_over_8_6_6_passes(self):
        data = sheet(
            {"total_tip_pool": "200"},
            [
                {"staff_name": "A", "hours_worked": "8", "paper_tip_share": "80.00"},
                {"staff_name": "B", "hours_worked": "6", "paper_tip_share": "60.00"},
                {"staff_name": "C", "hours_worked": "6", "paper_tip_share": "60.00"},
            ],
        )
        result = run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        self.assertEqual(result["overall"], "pass")

    def test_100_over_1_1_1_passes(self):
        data = sheet(
            {"total_tip_pool": "100.00"},
            [
                {"staff_name": "A", "hours_worked": "1", "paper_tip_share": "33.34"},
                {"staff_name": "B", "hours_worked": "1", "paper_tip_share": "33.33"},
                {"staff_name": "C", "hours_worked": "1", "paper_tip_share": "33.33"},
            ],
        )
        result = run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        self.assertEqual(result["overall"], "pass", result["checks"])

    def test_blank_share_is_never_zero(self):
        data = copy.deepcopy(TIP_SAMPLE)
        data["rows"][1]["cells"]["paper_tip_share"]["value"] = None
        result = run_checks("restaurant_tip_split", data, {})
        self.assertEqual(find(result, "tip_total")["status"], "cannot_check")

    def test_blank_hours_is_never_zero(self):
        data = copy.deepcopy(TIP_SAMPLE)
        data["rows"][2]["cells"]["hours_worked"]["value"] = None
        result = run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        check = find(result, "hours_split")
        self.assertEqual(check["status"], "cannot_check")
        self.assertIn("no hours", check["message"])
        self.assertNotIn("calculated_shares", result["suggestions"])

    def test_total_tolerance_is_two_cents(self):
        data = copy.deepcopy(TIP_SAMPLE)
        data["rows"][1]["cells"]["paper_tip_share"]["value"] = "59.98"
        self.assertEqual(find(run_checks("restaurant_tip_split", data, {}), "tip_total")["status"], "pass")
        data["rows"][1]["cells"]["paper_tip_share"]["value"] = "59.97"
        self.assertEqual(find(run_checks("restaurant_tip_split", data, {}), "tip_total")["status"], "mismatch")

    def test_row_tolerance_is_one_cent(self):
        data = copy.deepcopy(TIP_SAMPLE)
        data["rows"][1]["cells"]["paper_tip_share"]["value"] = "59.99"
        result = run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        self.assertEqual(find(result, "hours_split")["status"], "pass")
        data["rows"][1]["cells"]["paper_tip_share"]["value"] = "59.98"
        result = run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        self.assertEqual(find(result, "hours_split:r1")["status"], "mismatch")

    def test_never_changes_input(self):
        data = copy.deepcopy(TIP_SAMPLE)
        run_checks("restaurant_tip_split", data, {"split_by_hours": True})
        self.assertEqual(data, TIP_SAMPLE)

    def test_no_floats_in_result(self):
        result = run_checks("restaurant_tip_split", TIP_SAMPLE, {"split_by_hours": True})
        self.assertFalse([v for v in walk(result) if isinstance(v, float)])


class SalonTests(unittest.TestCase):
    def data(self, **overrides):
        rows = [
            {"staff_name": "Ana", "service_amount": "100", "tip_amount": "20", "extra_charge": None, "paper_row_total": "120"},
            {"staff_name": "Ben", "service_amount": "150", "tip_amount": "30", "extra_charge": None, "paper_row_total": "180"},
        ]
        header = {"sheet_date": "2026-11-28", "paper_grand_total": "300"}
        header.update(overrides)
        return sheet(header, rows)

    def test_spec_example_passes(self):
        result = run_checks("salon_daily_services", self.data(), {})
        self.assertEqual(result["overall"], "pass", result["checks"])
        self.assertEqual(find(result, "grand_total")["expected"], "300.00")

    def test_extra_charge_is_added(self):
        data = self.data(paper_grand_total="315")
        data["rows"][0]["cells"]["extra_charge"]["value"] = "15"
        data["rows"][0]["cells"]["paper_row_total"]["value"] = "135"
        self.assertEqual(run_checks("salon_daily_services", data, {})["overall"], "pass")

    def test_blank_tip_cannot_check(self):
        data = self.data()
        data["rows"][1]["cells"]["tip_amount"]["value"] = None
        check = find(run_checks("salon_daily_services", data, {}), "row_total:r1")
        self.assertEqual(check["status"], "cannot_check")
        self.assertIn("Enter 0", check["message"])

    def test_row_mismatch(self):
        data = self.data()
        data["rows"][1]["cells"]["paper_row_total"]["value"] = "170"
        check = find(run_checks("salon_daily_services", data, {}), "row_total:r1")
        self.assertEqual(check["status"], "mismatch")
        self.assertEqual(check["difference"], "-10.00")

    def test_row_tolerance(self):
        data = self.data(paper_grand_total="300.01")
        data["rows"][0]["cells"]["paper_row_total"]["value"] = "120.01"
        result = run_checks("salon_daily_services", data, {})
        self.assertEqual(result["overall"], "pass")
        data["rows"][0]["cells"]["paper_row_total"]["value"] = "120.02"
        self.assertEqual(find(run_checks("salon_daily_services", data, {}), "row_total:r0")["status"], "mismatch")

    def test_grand_total_tolerance(self):
        self.assertEqual(find(run_checks("salon_daily_services", self.data(paper_grand_total="300.02"), {}), "grand_total")["status"], "pass")
        self.assertEqual(find(run_checks("salon_daily_services", self.data(paper_grand_total="300.03"), {}), "grand_total")["status"], "mismatch")

    def test_blank_grand_total(self):
        self.assertEqual(find(run_checks("salon_daily_services", self.data(paper_grand_total=None), {}), "grand_total")["status"], "cannot_check")

    def test_decimal_cents_add_exactly(self):
        rows = [{"staff_name": "A", "service_amount": "0.10", "tip_amount": "0.20", "extra_charge": None, "paper_row_total": "0.30"}] * 10
        data = sheet({"paper_grand_total": "3.00"}, rows)
        for i, row in enumerate(data["rows"]):
            row["id"] = f"r{i}"
        result = run_checks("salon_daily_services", data, {})
        grand = find(result, "grand_total")
        self.assertEqual(grand["status"], "pass")
        self.assertEqual(grand["difference"], "0.00")


class TimesheetTests(unittest.TestCase):
    def row(self, start, end, brk, paper, name="Maria"):
        return {"staff_name": name, "start_time": start, "end_time": end, "break_minutes": brk, "paper_hours": paper}

    def test_day_shift(self):
        self.assertEqual(worked_hours(9 * 60, 17 * 60, Decimal(30)), (Decimal("7.50"), False))
        result = run_checks("cleaning_timesheet", sheet({"paper_total_hours": "7.5"}, [self.row("09:00", "17:00", "30", "7.50")]), {})
        self.assertEqual(result["overall"], "pass", result["checks"])

    def test_overnight_shift(self):
        self.assertEqual(worked_hours(22 * 60, 6 * 60, Decimal(30)), (Decimal("7.50"), True))
        result = run_checks("cleaning_timesheet", sheet({"paper_total_hours": "7.50"}, [self.row("22:00", "06:00", "30", "7.50")]), {})
        self.assertEqual(find(result, "row_hours")["status"], "pass")
        self.assertEqual(find(result, "overnight:r0")["status"], "warning")

    def test_same_start_and_end_warns(self):
        result = run_checks("cleaning_timesheet", sheet({}, [self.row("09:00", "09:00", "0", "8")]), {})
        self.assertEqual(find(result, "same_time:r0")["status"], "warning")

    def test_long_shift_warns(self):
        result = run_checks("cleaning_timesheet", sheet({"paper_total_hours": "16.5"}, [self.row("06:00", "23:00", "30", "16.50")]), {})
        self.assertEqual(find(result, "long_shift:r0")["status"], "warning")
        self.assertEqual(find(result, "row_hours")["status"], "pass")

    def test_break_longer_than_shift_is_mismatch(self):
        result = run_checks("cleaning_timesheet", sheet({}, [self.row("09:00", "10:00", "90", "0")]), {})
        self.assertEqual(find(result, "row_hours:r0")["status"], "mismatch")

    def test_blank_break_cannot_check(self):
        result = run_checks("cleaning_timesheet", sheet({}, [self.row("09:00", "17:00", None, "8")]), {})
        check = find(result, "row_hours:r0")
        self.assertEqual(check["status"], "cannot_check")
        self.assertIn("Enter 0", check["message"])

    def test_hours_tolerance(self):
        ok = run_checks("cleaning_timesheet", sheet({}, [self.row("09:00", "17:00", "30", "7.52")]), {})
        self.assertEqual(find(ok, "row_hours")["status"], "pass")
        bad = run_checks("cleaning_timesheet", sheet({}, [self.row("09:00", "17:00", "30", "7.53")]), {})
        self.assertEqual(find(bad, "row_hours:r0")["status"], "mismatch")

    def test_total_hours(self):
        rows = [self.row("09:00", "17:00", "30", "7.50"), self.row("22:00", "06:00", "30", "7.50", "Dev")]
        self.assertEqual(find(run_checks("cleaning_timesheet", sheet({"paper_total_hours": "15"}, rows), {}), "total_hours")["status"], "pass")
        self.assertEqual(find(run_checks("cleaning_timesheet", sheet({"paper_total_hours": "14"}, rows), {}), "total_hours")["status"], "mismatch")

    def test_bad_time_format(self):
        self.assertIsNone(parse_time(None))
        self.assertEqual(parse_time("7:05"), 425)
        result = run_checks("cleaning_timesheet", sheet({}, [self.row("9am", "17:00", "0", "8")]), {})
        self.assertEqual(find(result, "row_hours:r0")["status"], "cannot_check")


class TradesTests(unittest.TestCase):
    def data(self, **header):
        base = {
            "sheet_date": "2026-11-28",
            "job_number": "J-1",
            "paper_labour_total": "250",
            "paper_materials_total": "120",
            "paper_expenses_total": "30",
            "paper_grand_total": "400",
        }
        base.update(header)
        rows = [
            {"item_description": "Labour", "category": "labour", "quantity_or_hours": "5", "unit_rate": "50", "paper_line_total": "250"},
            {"item_description": "Parts", "category": "materials", "quantity_or_hours": None, "unit_rate": None, "paper_line_total": "120"},
            {"item_description": "Parking", "category": "expense", "quantity_or_hours": None, "unit_rate": None, "paper_line_total": "30"},
        ]
        return sheet(base, rows)

    def test_spec_example(self):
        result = run_checks("trades_job_sheet", self.data(), {})
        self.assertEqual(result["overall"], "pass", result["checks"])
        self.assertEqual(find(result, "grand_total")["expected"], "400.00")

    def test_line_mismatch(self):
        data = self.data()
        data["rows"][0]["cells"]["paper_line_total"]["value"] = "240"
        result = run_checks("trades_job_sheet", data, {})
        self.assertEqual(find(result, "line:r0")["status"], "mismatch")
        self.assertEqual(find(result, "category:labour")["status"], "mismatch")

    def test_empty_category_with_blank_total_counts_as_zero(self):
        data = self.data(paper_expenses_total=None, paper_grand_total="370")
        data["rows"].pop()
        result = run_checks("trades_job_sheet", data, {})
        self.assertEqual(result["overall"], "pass", result["checks"])

    def test_blank_category_total_with_lines_cannot_check(self):
        result = run_checks("trades_job_sheet", self.data(paper_materials_total=None), {})
        self.assertEqual(find(result, "category:materials")["status"], "cannot_check")
        self.assertEqual(find(result, "grand_total")["status"], "cannot_check")

    def test_grand_total_mismatch(self):
        check = find(run_checks("trades_job_sheet", self.data(paper_grand_total="410"), {}), "grand_total")
        self.assertEqual(check["status"], "mismatch")
        self.assertEqual(check["difference"], "10.00")

    def test_missing_category(self):
        data = self.data()
        data["rows"][1]["cells"]["category"]["value"] = None
        self.assertEqual(find(run_checks("trades_job_sheet", data, {}), "categories")["status"], "cannot_check")


class CashCountTests(unittest.TestCase):
    def data(self, **header):
        base = {
            "sheet_date": "2026-11-28",
            "opening_float": "200",
            "cash_sales": "500",
            "cash_refunds": "50",
            "cash_expenses": "25",
            "paper_counted_total": "620",
            "paper_variance": "-5.00",
        }
        base.update(header)
        rows = [
            {"denomination_label": "$100", "count": "4", "unit_value": "100", "paper_line_total": "400"},
            {"denomination_label": "$20", "count": "8", "unit_value": "20", "paper_line_total": "160"},
            {"denomination_label": "$10", "count": "5", "unit_value": "10", "paper_line_total": "50"},
            {"denomination_label": "$5", "count": "2", "unit_value": "5", "paper_line_total": "10"},
        ]
        return sheet(base, rows)

    def test_spec_example(self):
        result = run_checks("shop_cash_count", self.data(), {})
        self.assertEqual(result["overall"], "pass", result["checks"])
        summary = {item["label"]: item for item in result["summary"]}
        self.assertEqual(summary["Expected cash"]["value"], "625.00")
        self.assertEqual(summary["Counted cash"]["value"], "620.00")
        self.assertEqual(summary["Variance"]["value"], "-5.00")
        self.assertEqual(summary["Variance"]["text"], "$5.00 short")

    def test_variance_mismatch(self):
        check = find(run_checks("shop_cash_count", self.data(paper_variance="5.00"), {}), "variance")
        self.assertEqual(check["status"], "mismatch")

    def test_line_mismatch(self):
        data = self.data()
        data["rows"][1]["cells"]["paper_line_total"]["value"] = "180"
        result = run_checks("shop_cash_count", data, {})
        self.assertEqual(find(result, "line:r1")["status"], "mismatch")
        self.assertEqual(find(result, "counted_total")["status"], "pass")

    def test_no_rows_uses_paper_counted_total(self):
        data = self.data()
        data["rows"] = []
        result = run_checks("shop_cash_count", data, {})
        self.assertEqual(find(result, "variance")["status"], "pass")

    def test_blank_refunds_is_never_zero(self):
        result = run_checks("shop_cash_count", self.data(cash_refunds=None), {})
        self.assertEqual(find(result, "expected_cash")["status"], "cannot_check")
        self.assertEqual(find(result, "variance")["status"], "cannot_check")

    def test_blank_paper_variance(self):
        check = find(run_checks("shop_cash_count", self.data(paper_variance=None), {}), "variance")
        self.assertEqual(check["status"], "cannot_check")
        self.assertIn("$5.00 short", check["message"])

    def test_over_is_positive(self):
        check = find(run_checks("shop_cash_count", self.data(paper_counted_total="630", paper_variance="5"), {}), "counted_total")
        self.assertEqual(check["status"], "mismatch")


class ParsingTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(parse_number("$1,250.50"), Decimal("1250.50"))
        self.assertEqual(parse_number("(5.00)"), Decimal("-5.00"))
        self.assertEqual(parse_number("-$5"), Decimal("-5"))
        self.assertIsNone(parse_number(None))
        self.assertEqual(type(parse_number("abc")).__name__, "Invalid")
        self.assertEqual(type(parse_number("1e5")).__name__, "Invalid")
        self.assertEqual(type(parse_number("NaN")).__name__, "Invalid")


if __name__ == "__main__":
    unittest.main()
