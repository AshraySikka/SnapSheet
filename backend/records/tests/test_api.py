import copy
import io
import os
import zipfile

from django.core.cache import cache
from openpyxl import load_workbook
from PIL import Image
from rest_framework.test import APIClient

from records.models import SheetRecord
from records.tests.helpers import APITestBase, User, png_bytes, upload


class AuthTests(APITestBase):
    def test_register_signs_in_and_me_reports_user(self):
        client = APIClient()
        response = client.post("/api/auth/register/", {"email": "New@Example.com", "password": "a sturdy passphrase"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["user"]["email"], "new@example.com")
        self.assertEqual(client.get("/api/auth/me/").json()["user"]["email"], "new@example.com")
        self.assertTrue(response.cookies["sessionid"]["httponly"])

    def test_register_rejects_weak_password_and_duplicates(self):
        client = APIClient()
        weak = client.post("/api/auth/register/", {"email": "a@example.com", "password": "12345678"}, format="json")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.json()["fields"])
        dup = client.post("/api/auth/register/", {"email": "owner@example.com", "password": "a sturdy passphrase"}, format="json")
        self.assertEqual(dup.status_code, 400)

    def test_login_logout_and_bad_password(self):
        client = APIClient()
        bad = client.post("/api/auth/login/", {"email": "owner@example.com", "password": "wrong password"}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = client.post("/api/auth/login/", {"email": "OWNER@example.com", "password": "correct horse battery"}, format="json")
        self.assertEqual(good.status_code, 200)
        self.assertEqual(client.post("/api/auth/logout/").status_code, 204)
        self.assertIsNone(client.get("/api/auth/me/").json()["user"])

    def test_csrf_is_enforced_on_login_and_writes(self):
        client = APIClient(enforce_csrf_checks=True)
        blocked = client.post("/api/auth/login/", {"email": "owner@example.com", "password": "correct horse battery"}, format="json")
        self.assertEqual(blocked.status_code, 403)
        token = client.get("/api/auth/csrf/").json()["csrfToken"]
        ok = client.post(
            "/api/auth/login/", {"email": "owner@example.com", "password": "correct horse battery"},
            format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        )
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertTrue(token)
        no_token = client.post("/api/records/sample/", {"sheet_type": "restaurant_tip_split"}, format="json")
        self.assertEqual(no_token.status_code, 403)
        self.assertEqual(no_token.json()["code"], "csrf_failed")
        with_token = client.post(
            "/api/records/sample/", {"sheet_type": "restaurant_tip_split"},
            format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        )
        self.assertEqual(with_token.status_code, 201)

    def test_unauthenticated_gets_401(self):
        response = APIClient().get("/api/records/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "not_authenticated")

    def test_login_is_throttled(self):
        cache.clear()
        client = APIClient()
        codes = [
            client.post("/api/auth/login/", {"email": "owner@example.com", "password": "nope nope"}, format="json").status_code
            for _ in range(11)
        ]
        self.assertEqual(codes[-1], 429)


class OwnershipTests(APITestBase):
    def test_every_record_endpoint_hides_other_users_records(self):
        record = self.sample()
        rid = record["id"]
        other = self.other_client
        checks = [
            other.get(f"/api/records/{rid}/"),
            other.patch(f"/api/records/{rid}/", {"title": "x"}, format="json"),
            other.post(f"/api/records/{rid}/approve/", {}, format="json"),
            other.post(f"/api/records/{rid}/extract/"),
            other.post(f"/api/records/{rid}/manual/"),
            other.get(f"/api/records/{rid}/image/"),
            other.get(f"/api/records/{rid}/image/?variant=thumb"),
            other.get(f"/api/records/{rid}/image/?variant=preview"),
            other.get(f"/api/records/{rid}/export/"),
            other.delete(f"/api/records/{rid}/"),
        ]
        self.assertEqual([r.status_code for r in checks], [404] * len(checks))
        self.assertEqual(other.get("/api/records/").json()["count"], 0)
        self.assertTrue(SheetRecord.objects.filter(pk=rid).exists())

    def test_filtered_export_only_includes_own_records(self):
        record = self.sample()
        self.approve(record["id"], acknowledge_issues=True)  # Blocked: unclear cell not checked yet.
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", verified=True)
        self.patch(record["id"], {"data": data})
        self.assertEqual(self.approve(record["id"], acknowledge_issues=True).status_code, 200)
        self.assertEqual(self.other_client.get("/api/records/export/").status_code, 400)
        self.assertEqual(self.client.get("/api/records/export/").status_code, 200)


class ReviewAndApprovalTests(APITestBase):
    def test_update_returns_fresh_math(self):
        record = self.sample()
        self.assertEqual(record["math_result"]["overall"], "mismatch")
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", "60.00")
        response = self.patch(record["id"], {"data": data, "check_options": {"split_by_hours": True}})
        self.assertEqual(response.status_code, 200)
        result = response.json()["math_result"]
        self.assertEqual(result["overall"], "pass", result["checks"])

    def test_original_ai_output_is_never_edited(self):
        record = self.sample()
        data = self.set_cell(copy.deepcopy(record["data"]), 0, "staff_name", "Johnny")
        updated = self.patch(record["id"], {"data": data}).json()
        self.assertEqual(updated["extracted_data"]["rows"][0]["staff_name"]["value"], "John")
        self.assertEqual(updated["data"]["rows"][0]["cells"]["staff_name"]["value"], "Johnny")

    def test_low_confidence_cell_blocks_until_checked(self):
        record = self.sample()
        blocked = self.approve(record["id"], acknowledge_issues=True)
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.json()["code"], "unreviewed_low_confidence")
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", verified=True)
        self.patch(record["id"], {"data": data})
        needs_ack = self.approve(record["id"])
        self.assertEqual(needs_ack.status_code, 400)
        self.assertEqual(needs_ack.json()["code"], "needs_acknowledgement")
        approved = self.approve(record["id"], acknowledge_issues=True, override_note="Sarah's share confirmed with manager")
        self.assertEqual(approved.status_code, 200)
        body = approved.json()
        self.assertEqual(body["status"], "approved")
        self.assertTrue(body["approved_with_issues"])
        self.assertEqual(body["override_note"], "Sarah's share confirmed with manager")

    def test_editing_a_low_confidence_cell_counts_as_reviewed(self):
        record = self.sample()
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", "60.00")
        self.patch(record["id"], {"data": data, "check_options": {"split_by_hours": False}})
        approved = self.approve(record["id"])
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertFalse(approved.json()["approved_with_issues"])
        self.assertEqual(approved.json()["override_note"], "")

    def test_editing_approved_record_returns_it_to_draft(self):
        record = self.sample()
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", "60.00")
        self.patch(record["id"], {"data": data, "check_options": {"split_by_hours": False}})
        self.assertEqual(self.approve(record["id"]).json()["status"], "approved")
        edited = self.patch(record["id"], {"title": "Friday tips"}).json()
        self.assertEqual(edited["status"], "draft")
        self.assertIsNone(edited["approved_at"])
        self.assertEqual(self.client.get(f"/api/records/{record['id']}/export/").status_code, 409)

    def test_no_rows_blocks_approval(self):
        record = self.sample()
        data = copy.deepcopy(record["data"])
        data["rows"] = []
        self.patch(record["id"], {"data": data})
        response = self.approve(record["id"], acknowledge_issues=True)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "no_rows")

    def test_missing_required_and_invalid_values_block_approval(self):
        record = self.sample()
        data = self.set_cell(copy.deepcopy(record["data"]), 1, "paper_tip_share", "60.00")
        self.set_cell(data, None, "sheet_date", value=None)
        self.patch(record["id"], {"data": data})
        response = self.approve(record["id"], acknowledge_issues=True)
        self.assertEqual(response.json()["code"], "missing_required")
        self.set_cell(data, None, "sheet_date", "2026-11-31")
        self.patch(record["id"], {"data": data})
        response = self.approve(record["id"], acknowledge_issues=True)
        self.assertEqual(response.json()["code"], "invalid_values")

    def test_update_rejects_bad_shapes(self):
        record = self.sample()
        data = copy.deepcopy(record["data"])
        data["rows"][0]["cells"]["salary"] = {"value": "1"}
        self.assertEqual(self.patch(record["id"], {"data": data}).status_code, 400)
        data = copy.deepcopy(record["data"])
        data["rows"][0]["cells"]["hours_worked"]["value"] = 8
        self.assertEqual(self.patch(record["id"], {"data": data}).status_code, 400)
        self.assertEqual(self.patch(record["id"], {"check_options": {"split_by_hours": "yes"}}).status_code, 400)

    def test_blank_strings_are_stored_as_null(self):
        record = self.sample()
        data = self.set_cell(copy.deepcopy(record["data"]), 0, "hours_worked", "   ")
        updated = self.patch(record["id"], {"data": data}).json()
        self.assertIsNone(updated["data"]["rows"][0]["cells"]["hours_worked"]["value"])


class DeleteTests(APITestBase):
    def test_delete_removes_photo_files(self):
        record = self.sample()
        stored = SheetRecord.objects.get(pk=record["id"])
        paths = [stored.image.path, stored.thumbnail.path]
        self.assertTrue(all(os.path.exists(p) for p in paths))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(f"/api/records/{record['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(any(os.path.exists(p) for p in paths))
        self.assertEqual(self.client.get(f"/api/records/{record['id']}/").status_code, 404)


class UploadTests(APITestBase):
    def post_upload(self, file, sheet_type="cleaning_timesheet", **extra):
        return self.client.post("/api/records/", {"sheet_type": sheet_type, "image": file, **extra}, format="multipart")

    def stored_image(self, record_id):
        with SheetRecord.objects.get(pk=record_id).image.open("rb") as handle:
            return Image.open(io.BytesIO(handle.read()))

    def test_valid_png_is_saved_before_reading(self):
        response = self.post_upload(upload())
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["extraction_status"], "pending")
        self.assertEqual(self.stored_image(body["id"]).format, "JPEG")
        image = self.client.get(body["image_url"])
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image["Content-Type"], "image/jpeg")
        self.assertIn("private", image["Cache-Control"])

    def test_extension_is_not_trusted(self):
        fake = upload("receipt.jpg", b"this is not really an image", "image/jpeg")
        response = self.post_upload(fake)
        self.assertEqual(response.status_code, 400)
        self.assertIn("image", response.json()["fields"])

    def test_gif_is_rejected(self):
        buffer = io.BytesIO()
        Image.new("RGB", (40, 40)).save(buffer, "GIF")
        self.assertEqual(self.post_upload(upload("x.png", buffer.getvalue())).status_code, 400)

    def test_over_10_mb_is_rejected(self):
        big = upload("big.png", b"\x89PNG" + b"0" * (10 * 1024 * 1024 + 10))
        response = self.post_upload(big)
        self.assertEqual(response.status_code, 400)
        self.assertIn("10 MB", response.json()["detail"])

    def test_exif_orientation_applied_and_metadata_stripped(self):
        source = Image.new("RGB", (300, 120), "white")
        exif = Image.Exif()
        exif[0x0112] = 6  # Rotate 90 degrees clockwise to display.
        exif[0x010F] = "PhoneMaker"
        gps = exif.get_ifd(0x8825)
        gps[1] = "N"
        gps[2] = (43.0, 39.0, 0.0)
        buffer = io.BytesIO()
        source.save(buffer, "JPEG", exif=exif.tobytes())
        self.assertIn(0x8825, Image.open(io.BytesIO(buffer.getvalue())).getexif())
        response = self.post_upload(upload("photo.jpg", buffer.getvalue(), "image/jpeg"))
        self.assertEqual(response.status_code, 201, response.content)
        stored = self.stored_image(response.json()["id"])
        self.assertEqual(stored.size, (120, 300))
        self.assertEqual(len(stored.getexif()), 0)
        self.assertNotIn("exif", stored.info)
        self.assertNotIn("icc_profile", stored.info)
        self.assertNotIn("xmp", stored.info)

    def test_heic_is_accepted(self):
        buffer = io.BytesIO()
        Image.new("RGB", (200, 160), (200, 210, 220)).save(buffer, format="HEIF")
        response = self.post_upload(upload("IMG_0001.HEIC", buffer.getvalue(), "image/heic"))
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.stored_image(response.json()["id"]).size, (200, 160))

    def test_rotation_is_applied(self):
        response = self.post_upload(upload(content=png_bytes((300, 100))), rotation=90)
        self.assertEqual(self.stored_image(response.json()["id"]).size, (100, 300))
        self.assertEqual(self.post_upload(upload(), rotation=45).status_code, 400)

    def test_unknown_sheet_type(self):
        self.assertEqual(self.post_upload(upload(), sheet_type="payroll").status_code, 400)


class SearchTests(APITestBase):
    def test_keyword_type_and_date_filters(self):
        tips = self.sample("restaurant_tip_split")
        job = self.sample("trades_job_sheet")
        hits = self.client.get("/api/records/?q=SARAH").json()
        self.assertEqual([r["id"] for r in hits["results"]], [tips["id"]])
        both_terms = self.client.get("/api/records/?q=patel%20J-1042").json()
        self.assertEqual([r["id"] for r in both_terms["results"]], [job["id"]])
        self.assertEqual(self.client.get("/api/records/?q=sarah%20patel").json()["count"], 0)
        by_type = self.client.get("/api/records/?sheet_type=trades_job_sheet").json()
        self.assertEqual(by_type["count"], 1)
        day = tips["sheet_date"]
        self.assertEqual(self.client.get(f"/api/records/?date_from={day}&date_to={day}").json()["count"], 2)
        self.assertEqual(self.client.get("/api/records/?date_from=2000-01-01&date_to=2000-01-02").json()["count"], 0)
        self.assertEqual(self.client.get("/api/records/?date_from=yesterday").status_code, 400)
        self.assertEqual(self.client.get("/api/records/?status=draft").json()["count"], 2)
        self.assertEqual(self.client.get("/api/records/?status=approved").json()["count"], 0)

    def test_pagination(self):
        for _ in range(3):
            self.sample("shop_cash_count")
        page = self.client.get("/api/records/?page_size=2").json()
        self.assertEqual(page["count"], 3)
        self.assertEqual(len(page["results"]), 2)
        self.assertIsNotNone(page["next"])
        summary = page["results"][0]
        for key in ("thumbnail_url", "sheet_type_label", "key_total", "check_status", "sheet_date"):
            self.assertIn(key, summary)


class ExcelTests(APITestBase):
    def approved_sample(self, sheet_type="restaurant_tip_split", mutate=None):
        record = self.sample(sheet_type)
        data = copy.deepcopy(record["data"])
        for row in data["rows"]:
            for cell in row["cells"].values():
                cell["verified"] = True
        for cell in data["header"].values():
            cell["verified"] = True
        if mutate:
            mutate(data)
        response = self.patch(record["id"], {"data": data})
        self.assertEqual(response.status_code, 200, response.content)
        approved = self.approve(record["id"], acknowledge_issues=True, override_note="Checked by owner")
        self.assertEqual(approved.status_code, 200, approved.content)
        return approved.json()

    def download(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertIn("attachment", response["Content-Disposition"])
        return response.content

    def test_single_export_has_real_formats(self):
        record = self.approved_sample()
        content = self.download(f"/api/records/{record['id']}/export/")
        book = load_workbook(io.BytesIO(content))
        ws = book.active
        self.assertEqual(ws.freeze_panes, "A5")
        self.assertEqual(ws.auto_filter.ref, "A4:C7")
        self.assertTrue(ws["A4"].font.bold)
        self.assertEqual(ws["A5"].value, "John")
        self.assertEqual(float(ws["C5"].value), 80.0)
        self.assertIn("0.00", ws["C5"].number_format)
        self.assertEqual(ws["A8"].value, "Total")
        self.assertEqual(float(ws["C8"].value), 195.0)
        values = [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
        self.assertIn("Checked by owner", values)
        self.assertTrue(any("Mismatch" == v for v in values))

    def test_formula_injection_is_written_as_text(self):
        payloads = ['=HYPERLINK("http://evil.example","click")', "+SUM(1,1)", "-2+3", "@cmd"]

        def mutate(data):
            for i, text in enumerate(payloads[:3]):
                data["rows"][i]["cells"]["staff_name"]["value"] = text
            data["header"]["notes"]["value"] = payloads[3]

        record = self.approved_sample(mutate=mutate)
        content = self.download(f"/api/records/{record['id']}/export/")
        ws = load_workbook(io.BytesIO(content)).active
        found = {c.value: c.data_type for row in ws.iter_rows() for c in row if c.value in payloads}
        self.assertEqual(set(found), set(payloads))
        self.assertTrue(all(kind == "s" for kind in found.values()), found)
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            sheet_xml = archive.read("xl/worksheets/sheet1.xml").decode()
        self.assertNotIn("<f>", sheet_xml)

    def test_draft_cannot_be_exported(self):
        record = self.sample()
        self.assertEqual(self.client.get(f"/api/records/{record['id']}/export/").status_code, 409)

    def test_filtered_export_one_sheet_per_type(self):
        self.approved_sample("restaurant_tip_split")
        self.approved_sample("shop_cash_count")
        self.sample("salon_daily_services")  # Draft: never exported.
        book = load_workbook(io.BytesIO(self.download("/api/records/export/")))
        self.assertEqual(book.sheetnames, ["Summary", "Restaurant tip split", "Shop cash count"])
        self.assertEqual(book["Summary"].max_row, 3)
        self.assertEqual(book["Summary"].freeze_panes, "A2")
        only_cash = load_workbook(io.BytesIO(self.download("/api/records/export/?sheet_type=shop_cash_count")))
        self.assertEqual(only_cash.sheetnames, ["Summary", "Shop cash count"])
        self.assertEqual(self.client.get("/api/records/export/?q=nothing-matches").status_code, 400)
