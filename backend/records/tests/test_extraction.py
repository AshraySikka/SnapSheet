"""AI extraction tests. Mocks live only here, never in app code."""
import copy
import json
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2 as httpx
import openai
from django.test import SimpleTestCase

from records.models import SheetRecord
from records.services.extraction import run_extraction
from records.services.extraction.providers import ClaudeProvider, OpenAIProvider, ProviderError
from records.services.extraction.schema import json_schema
from records.services.sheet_types import SHEET_TYPES, get_type
from records.tests.helpers import APITestBase, upload

TIMESHEET = get_type("cleaning_timesheet")


def ai_cell(value, confidence="high", note=""):
    return {"value": value, "confidence": confidence, "note": note}


VALID = {
    "header": {"sheet_date": ai_cell("2026-11-28"), "paper_total_hours": ai_cell("7.50"), "notes": ai_cell("")},
    "rows": [
        {
            "staff_name": ai_cell("Maria"),
            "job_location": ai_cell("Office"),
            "start_time": ai_cell("09:00"),
            "end_time": ai_cell("17:00"),
            "break_minutes": ai_cell("30"),
            "paper_hours": ai_cell("7.50", "Medium", "Could be 7.5 or 7.8"),
        }
    ],
    "sheet_note": "",
}


def claude_response(payload=VALID, stop_reason="end_turn", text=None):
    body = text if text is not None else json.dumps(payload)
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking="", signature="sig"),
            SimpleNamespace(type="text", text=body),
        ],
    )


def openai_response(payload=VALID, status="completed", refusal=False):
    part = SimpleNamespace(type="refusal", refusal="no") if refusal else SimpleNamespace(type="output_text", text=json.dumps(payload))
    return SimpleNamespace(
        status=status,
        output=[SimpleNamespace(type="message", content=[part])],
        output_text="" if refusal else json.dumps(payload),
    )


class SchemaTests(SimpleTestCase):
    def test_every_object_forbids_extra_keys_and_requires_all(self):
        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertIs(node.get("additionalProperties"), False)
                    self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
                self.assertNotIn("anyOf", node)  # Stay well under the 16 union limit.
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        for type_def in SHEET_TYPES.values():
            walk(json_schema(type_def))


class ClaudeProviderTests(SimpleTestCase):
    def run_claude(self, response=None, error=None, effort="medium"):
        with mock.patch("anthropic.Anthropic") as client_class:
            create = client_class.return_value.messages.create
            if error:
                create.side_effect = error
            else:
                create.return_value = response or claude_response()
            provider = ClaudeProvider("key", "claude-sonnet-5-5", effort, 60.0)
            try:
                return provider.extract("aGVsbG8=", TIMESHEET), client_class, create
            except ProviderError as exc:
                return exc, client_class, create

    def test_request_shape_follows_model_rules(self):
        result, client_class, create = self.run_claude()
        self.assertEqual(result["rows"][0]["staff_name"]["value"], "Maria")
        self.assertEqual(result["rows"][0]["paper_hours"]["confidence"], "medium")
        client_class.assert_called_once_with(api_key="key", max_retries=0, timeout=60.0)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "claude-sonnet-5-5")
        self.assertEqual(kwargs["max_tokens"], 16000)
        self.assertEqual(kwargs["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(kwargs["output_config"]["effort"], "medium")
        for banned in ("temperature", "top_p", "top_k", "tool_choice", "thinking", "tools"):
            self.assertNotIn(banned, kwargs)
        self.assertEqual([m["role"] for m in kwargs["messages"]], ["user"])  # No assistant prefill.
        image_block = kwargs["messages"][0]["content"][0]
        self.assertEqual(image_block["source"]["media_type"], "image/jpeg")

    def test_unknown_effort_falls_back_to_medium(self):
        _, _, create = self.run_claude(effort="turbo")
        self.assertEqual(create.call_args.kwargs["output_config"]["effort"], "medium")

    def test_failures_map_to_reasons(self):
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        cases = {
            "refusal": dict(response=claude_response(stop_reason="refusal")),
            "truncated": dict(response=claude_response(stop_reason="max_tokens")),
            "invalid_json": dict(response=claude_response(text="{not json")),
            "schema_invalid": dict(response=claude_response(payload={"header": {}, "rows": [], "sheet_note": ""})),
            "no_rows": dict(response=claude_response(payload={**VALID, "rows": []})),
            "empty_output": dict(response=claude_response(text="   ")),
            "rate_limited": dict(error=anthropic.RateLimitError("slow down", response=httpx.Response(429, request=request), body=None)),
            "timeout": dict(error=anthropic.APITimeoutError(request=request)),
            "api_error_500": dict(error=anthropic.InternalServerError("boom", response=httpx.Response(500, request=request), body=None)),
        }
        for reason, kwargs in cases.items():
            with self.subTest(reason=reason):
                result, _, _ = self.run_claude(**kwargs)
                self.assertIsInstance(result, ProviderError)
                self.assertEqual(result.reason, reason)


class OpenAIProviderTests(SimpleTestCase):
    def run_openai(self, response=None, error=None):
        with mock.patch("openai.OpenAI") as client_class:
            create = client_class.return_value.responses.create
            if error:
                create.side_effect = error
            else:
                create.return_value = response or openai_response()
            provider = OpenAIProvider("key", "gpt-6-luna", 60.0)
            try:
                return provider.extract("aGVsbG8=", TIMESHEET), client_class, create
            except ProviderError as exc:
                return exc, client_class, create

    def test_request_shape(self):
        result, client_class, create = self.run_openai()
        self.assertEqual(result["rows"][0]["end_time"]["value"], "17:00")
        client_class.assert_called_once_with(api_key="key", max_retries=0, timeout=60.0)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "gpt-6-luna")
        self.assertIs(kwargs["store"], False)
        self.assertEqual(kwargs["text"]["format"]["type"], "json_schema")
        self.assertIs(kwargs["text"]["format"]["strict"], True)
        image = kwargs["input"][0]["content"][1]
        self.assertEqual(image["type"], "input_image")
        self.assertTrue(image["image_url"].startswith("data:image/jpeg;base64,"))

    def test_failures(self):
        request = httpx.Request("POST", "https://api.openai.com/v1/responses")
        cases = {
            "truncated": dict(response=openai_response(status="incomplete")),
            "refusal": dict(response=openai_response(refusal=True)),
            "rate_limited": dict(error=openai.RateLimitError("slow", response=httpx.Response(429, request=request), body=None)),
            "timeout": dict(error=openai.APITimeoutError(request=request)),
        }
        for reason, kwargs in cases.items():
            with self.subTest(reason=reason):
                result, _, _ = self.run_openai(**kwargs)
                self.assertEqual(result.reason, reason)


class FakeProvider:
    def __init__(self, name, configured=True, result=None, reason=None):
        self.name = name
        self.model = f"{name}-model"
        self._configured = configured
        self._result = result
        self._reason = reason
        self.calls = 0

    def configured(self):
        return self._configured

    def extract(self, image_b64, type_def):
        self.calls += 1
        if self._reason:
            raise ProviderError(self._reason)
        return copy.deepcopy(self._result)


class FallbackTests(SimpleTestCase):
    def test_claude_first(self):
        claude, gpt = FakeProvider("claude", result=VALID), FakeProvider("openai", result=VALID)
        outcome = run_extraction(lambda: "img", TIMESHEET, [claude, gpt])
        self.assertTrue(outcome.ok)
        self.assertEqual(outcome.provider, "claude")
        self.assertEqual(gpt.calls, 0)

    def test_every_claude_failure_falls_back_to_openai(self):
        for reason in ("not_configured", "api_error_500", "rate_limited", "timeout", "refusal", "truncated", "schema_invalid", "no_rows"):
            with self.subTest(reason=reason):
                claude = FakeProvider("claude", configured=reason != "not_configured", reason=reason)
                gpt = FakeProvider("openai", result=VALID)
                with self.assertLogs("records", "WARNING") as logs:
                    outcome = run_extraction(lambda: "img", TIMESHEET, [claude, gpt], record_id="r1")
                self.assertTrue(outcome.ok)
                self.assertEqual(outcome.provider, "openai")
                self.assertEqual(outcome.attempts, [{"provider": "claude", "reason": reason}])
                joined = "\n".join(logs.output)
                self.assertIn(reason, joined)
                self.assertNotIn("Maria", joined)  # Never log document contents.

    def test_both_fail(self):
        outcome = run_extraction(
            lambda: "img", TIMESHEET, [FakeProvider("claude", reason="timeout"), FakeProvider("openai", reason="api_error_503")]
        )
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.code, "failed")
        self.assertIn("photo is saved", outcome.message)

    def test_no_keys_never_loads_the_image(self):
        loader = mock.Mock(return_value="img")
        outcome = run_extraction(loader, TIMESHEET, [FakeProvider("claude", configured=False), FakeProvider("openai", configured=False)])
        self.assertEqual(outcome.code, "not_configured")
        loader.assert_not_called()


class ExtractEndpointTests(APITestBase):
    def create_upload(self):
        response = self.client.post(
            "/api/records/", {"sheet_type": "cleaning_timesheet", "image": upload()}, format="multipart"
        )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_no_keys_keeps_photo_and_offers_manual(self):
        record = self.create_upload()
        response = self.client.post(f"/api/records/{record['id']}/extract/")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["code"], "extraction_not_configured")
        self.assertEqual(body["record"]["extraction_status"], "failed")
        self.assertEqual(self.client.get(record["image_url"]).status_code, 200)
        self.assertEqual(body["record"]["data"]["rows"], [])  # Never sample data for a real photo.
        manual = self.client.post(f"/api/records/{record['id']}/manual/")
        self.assertEqual(manual.status_code, 200)
        self.assertEqual(manual.json()["source"], "manual")
        self.assertEqual(len(manual.json()["data"]["rows"]), 1)

    def test_fallback_through_the_api(self):
        record = self.create_upload()
        providers = [FakeProvider("claude", reason="timeout"), FakeProvider("openai", result=VALID)]
        with mock.patch("records.services.extraction.default_providers", return_value=providers):
            response = self.client.post(f"/api/records/{record['id']}/extract/")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["source"], "openai")
        self.assertEqual(body["extraction_status"], "succeeded")
        self.assertEqual(body["extraction_provider"], "openai")
        self.assertIsNone(body["data"]["header"]["notes"]["value"])  # Empty string from AI becomes null.
        self.assertEqual(body["data"]["rows"][0]["id"], "x0")
        self.assertEqual(body["math_result"]["overall"], "pass")
        stored = SheetRecord.objects.get(pk=record["id"])
        self.assertEqual(stored.extraction_meta["attempts"], [{"provider": "claude", "reason": "timeout"}])

    def test_failure_then_retry(self):
        record = self.create_upload()
        failing = [FakeProvider("claude", reason="refusal"), FakeProvider("openai", reason="truncated")]
        with mock.patch("records.services.extraction.default_providers", return_value=failing):
            failed = self.client.post(f"/api/records/{record['id']}/extract/")
        self.assertEqual(failed.status_code, 502)
        self.assertEqual(failed.json()["record"]["extraction_status"], "failed")
        working = [FakeProvider("claude", result=VALID), FakeProvider("openai", result=VALID)]
        with mock.patch("records.services.extraction.default_providers", return_value=working):
            retried = self.client.post(f"/api/records/{record['id']}/extract/")
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json()["source"], "claude")
        again = self.client.post(f"/api/records/{record['id']}/extract/")
        self.assertEqual(again.status_code, 409)

    def test_samples_and_running_extractions_are_not_re_read(self):
        sample = self.sample()
        self.assertEqual(self.client.post(f"/api/records/{sample['id']}/extract/").status_code, 409)
        record = self.create_upload()
        SheetRecord.objects.filter(pk=record["id"]).update(extraction_status="processing")
        from django.utils import timezone

        SheetRecord.objects.filter(pk=record["id"]).update(extraction_started_at=timezone.now())
        self.assertEqual(self.client.post(f"/api/records/{record['id']}/extract/").status_code, 409)
        self.assertEqual(self.patch(record["id"], {"title": "x"}).status_code, 409)


class SdkWireTests(SimpleTestCase):
    """Run the real installed SDKs against a local fake server and inspect the JSON they send."""

    def serve(self, reply: dict):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("content-length", 0))
                captured["path"] = self.path
                captured["body"] = json.loads(self.rfile.read(length))
                payload = json.dumps(reply).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", captured

    def test_anthropic_sdk_sends_output_config(self):
        reply = {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
            "content": [{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": json.dumps(VALID)}],
            "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 5, "output_tokens": 5},
        }
        base_url, captured = self.serve(reply)
        env = {"ANTHROPIC_BASE_URL": base_url, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
        with mock.patch.dict("os.environ", env):
            result = ClaudeProvider("test-key", "claude-sonnet-5-5", "medium", 10.0).extract("aGVsbG8=", TIMESHEET)
        self.assertEqual(result["rows"][0]["staff_name"]["value"], "Maria")
        body = captured["body"]
        self.assertEqual(captured["path"], "/v1/messages")
        self.assertEqual(body["output_config"]["effort"], "medium")
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        self.assertIs(body["output_config"]["format"]["schema"]["additionalProperties"], False)
        for banned in ("temperature", "top_p", "top_k", "tool_choice", "thinking"):
            self.assertNotIn(banned, body)

    def test_openai_sdk_sends_strict_json_schema(self):
        reply = {
            "id": "resp_1", "object": "response", "created_at": 1, "status": "completed", "model": "gpt-6-luna",
            "output": [{"type": "message", "id": "m1", "status": "completed", "role": "assistant",
                        "content": [{"type": "output_text", "text": json.dumps(VALID), "annotations": []}]}],
            "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        }
        base_url, captured = self.serve(reply)
        env = {"OPENAI_BASE_URL": base_url, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
        with mock.patch.dict("os.environ", env):
            result = OpenAIProvider("test-key", "gpt-6-luna", 10.0).extract("aGVsbG8=", TIMESHEET)
        self.assertEqual(result["rows"][0]["end_time"]["value"], "17:00")
        body = captured["body"]
        self.assertEqual(captured["path"], "/responses")
        self.assertIs(body["store"], False)
        self.assertEqual(body["text"]["format"]["name"], "sheet_extraction")
        self.assertIs(body["text"]["format"]["strict"], True)
        self.assertEqual(body["input"][0]["content"][1]["detail"], "high")
