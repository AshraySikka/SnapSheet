#!/usr/bin/env python3
"""End-to-end smoke test against the live servers, through the Vite proxy.

Start both servers first (see README), then run from the backend venv:
    python scripts/smoke_test.py
    python scripts/smoke_test.py --base http://192.168.1.20:5173   # from another device's address

It registers a throwaway user, works through the main flow, opens the
exported workbooks, then deletes what it made.
"""
from __future__ import annotations

import argparse
import io
import sys
import uuid

import requests
from openpyxl import load_workbook

WRITE_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


class Smoke:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.session = requests.Session()
        # A browser sends Origin on unsafe requests. Django checks it against Host.
        self.session.headers.update({"Origin": self.base, "Referer": f"{self.base}/"})

    def call(self, method: str, path: str, expected: int | tuple[int, ...], **kwargs) -> requests.Response:
        headers = kwargs.pop("headers", {})
        token = self.session.cookies.get("csrftoken")
        if method in WRITE_METHODS and token:
            headers.setdefault("X-CSRFToken", token)
        response = self.session.request(method, f"{self.base}{path}", headers=headers, timeout=150, **kwargs)
        allowed = expected if isinstance(expected, tuple) else (expected,)
        if response.status_code not in allowed:
            fail(f"{method} {path} returned {response.status_code}, expected {expected}: {response.text[:400]}")
        return response


def ok(message: str) -> None:
    print(f"  ok   {message}")


def fail(message: str) -> None:
    print(f"  FAIL {message}")
    sys.exit(1)


def check(condition: bool, message: str) -> None:
    if not condition:
        fail(message)
    ok(message)


def verify_low_cells(data: dict) -> dict:
    for cell in data["header"].values():
        if cell["confidence"] == "low":
            cell["verified"] = True
    for row in data["rows"]:
        for cell in row["cells"].values():
            if cell["confidence"] == "low":
                cell["verified"] = True
    return data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:5173")
    args = parser.parse_args()
    s = Smoke(args.base)
    print(f"Smoke test against {s.base}")

    s.call("GET", "/api/auth/csrf/", 200)
    check(bool(s.session.cookies.get("csrftoken")), "CSRF cookie set through the proxy")
    email = f"smoke-{uuid.uuid4().hex[:10]}@example.com"
    password = "smoke test passphrase 42"
    blocked = s.session.post(f"{s.base}/api/auth/register/", json={"email": email, "password": password}, timeout=30)
    check(blocked.status_code == 403, "POST without the CSRF header is rejected (403)")

    registered = s.call("POST", "/api/auth/register/", 201, json={"email": email, "password": password})
    cookie_header = registered.headers.get("Set-Cookie", "")
    check("sessionid=" in cookie_header and "HttpOnly" in cookie_header, "register signs in with an HTTP-only session cookie")
    check(s.call("GET", "/api/auth/me/", 200).json()["user"]["email"] == email, "me returns the new user")

    record = s.call("POST", "/api/records/sample/", 201, json={"sheet_type": "restaurant_tip_split"}).json()
    rid = record["id"]
    tip_total = next(c for c in record["math_result"]["checks"] if c["id"] == "tip_total")
    check(tip_total["status"] == "mismatch" and tip_total["difference"] == "-5.00", "sample tip split is $5.00 short")

    photo = s.call("GET", record["image_url"], 200)
    check(photo.headers["Content-Type"] == "image/jpeg", "photo served through the owner-checked endpoint")
    check(requests.get(f"{s.base}{record['image_url']}", timeout=30).status_code == 401, "photo needs a signed-in owner")

    blocked = s.call("POST", f"/api/records/{rid}/approve/", 400, json={})
    check(blocked.json()["code"] == "unreviewed_low_confidence", "approval blocked until the unclear cell is checked")

    updated = s.call("PATCH", f"/api/records/{rid}/", 200, json={"check_options": {"split_by_hours": True}}).json()
    shares = [x["value"] for x in updated["math_result"]["suggestions"]["calculated_shares"]]
    check(shares == ["80.00", "60.00", "60.00"], "hours split gives 80.00, 60.00, 60.00")

    data = updated["data"]
    data["rows"][1]["cells"]["paper_tip_share"]["value"] = "60.00"
    edited = s.call("PATCH", f"/api/records/{rid}/", 200, json={"data": data}).json()
    check(edited["math_result"]["overall"] == "pass", "edit returns a fresh math result that now passes")

    approved = s.call("POST", f"/api/records/{rid}/approve/", 200, json={}).json()
    check(approved["status"] == "approved" and not approved["approved_with_issues"], "record approved without overrides")

    hits = s.call("GET", "/api/records/?q=SARAH&status=approved", 200).json()
    check(hits["count"] == 1 and hits["results"][0]["id"] == rid, "keyword search finds the record")

    workbook = load_workbook(io.BytesIO(s.call("GET", f"/api/records/{rid}/export/", 200).content))
    sheet = workbook.active
    check(sheet["A5"].value == "John" and float(sheet["C6"].value) == 60.0, "single export opens with real numbers")
    check(sheet.freeze_panes == "A5", "single export has frozen headers")

    cash = s.call("POST", "/api/records/sample/", 201, json={"sheet_type": "shop_cash_count"}).json()
    s.call("PATCH", f"/api/records/{cash['id']}/", 200, json={"data": verify_low_cells(cash["data"])})
    needs_ack = s.call("POST", f"/api/records/{cash['id']}/approve/", 400, json={})
    check(needs_ack.json()["code"] == "needs_acknowledgement", "mismatch needs an Approve anyway")
    forced = s.call("POST", f"/api/records/{cash['id']}/approve/", 200, json={"acknowledge_issues": True, "override_note": "Recounted the $20s"}).json()
    check(forced["approved_with_issues"] and forced["override_note"] == "Recounted the $20s", "approve anyway keeps the note")

    batch = load_workbook(io.BytesIO(s.call("GET", "/api/records/export/", 200).content))
    check(batch.sheetnames == ["Summary", "Restaurant tip split", "Shop cash count"], "filtered export has one sheet per type")
    notes = [c.value for row in batch["Summary"].iter_rows() for c in row]
    check("Recounted the $20s" in notes, "batch export includes the override note")

    upload = s.call(
        "POST", "/api/records/", 201,
        data={"sheet_type": "cleaning_timesheet", "rotation": "0"},
        files={"image": ("sheet.jpg", photo.content, "image/jpeg")},
    ).json()
    check(upload["extraction_status"] == "pending", "upload saves the photo before reading")
    extract = s.call("POST", f"/api/records/{upload['id']}/extract/", (200, 502, 503))
    if extract.status_code == 200:
        ok(f"AI extraction ran with {extract.json()['source']}")
    else:
        body = extract.json()
        check(body["record"]["extraction_status"] == "failed", f"extraction failed cleanly ({extract.status_code}): {body['detail']}")
        check(s.call("GET", upload["image_url"], 200).ok, "photo is kept after a failed read")
        manual = s.call("POST", f"/api/records/{upload['id']}/manual/", 200).json()
        check(manual["source"] == "manual" and len(manual["data"]["rows"]) == 1, "enter by hand works after a failed read")

    for record_id in (rid, cash["id"], upload["id"]):
        s.call("DELETE", f"/api/records/{record_id}/", 204)
    check(s.call("GET", f"/api/records/{rid}/", 404).status_code == 404, "deleted record is gone")
    check(s.call("GET", record["image_url"], 404).status_code == 404, "deleted photo is gone")

    s.call("POST", "/api/auth/logout/", 204)
    check(s.call("GET", "/api/records/", 401).status_code == 401, "signed out")
    print("All smoke checks passed.")


if __name__ == "__main__":
    main()
