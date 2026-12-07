"""AI providers. Each one reads a photo and returns schema-checked output.

Any failure raises ProviderError with a short reason code. Reason codes are
logged; document contents never are. SDK retries are off so the fallback
order is the only retry.
"""
from __future__ import annotations

import json
from typing import Protocol

from pydantic import ValidationError

from ..sheet_types import SheetTypeDef
from .prompt import SYSTEM_PROMPT, user_prompt
from .schema import json_schema, validate_output

MAX_OUTPUT_TOKENS = 16000
CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")


class ProviderError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Provider(Protocol):
    name: str
    model: str

    def configured(self) -> bool: ...

    def extract(self, image_b64: str, type_def: SheetTypeDef) -> dict: ...


def parse_output(text: str, type_def: SheetTypeDef) -> dict:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderError("invalid_json") from exc
    try:
        result = validate_output(type_def, payload)
    except ValidationError as exc:
        raise ProviderError("schema_invalid") from exc
    if not result["rows"]:
        raise ProviderError("no_rows")
    return result


class ClaudeProvider:
    name = "claude"

    def __init__(self, api_key: str, model: str, effort: str, timeout: float) -> None:
        self.api_key = api_key
        self.model = model
        self.effort = effort if effort in CLAUDE_EFFORTS else "medium"
        self.timeout = timeout

    def configured(self) -> bool:
        return bool(self.api_key)

    def extract(self, image_b64: str, type_def: SheetTypeDef) -> dict:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key, max_retries=0, timeout=self.timeout)
        try:
            # No temperature, top_p, top_k, prefill, forced tool_choice or
            # disabled thinking: each returns a 400 on this model family.
            response = client.messages.create(
                model=self.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
                            {"type": "text", "text": user_prompt(type_def)},
                        ],
                    }
                ],
                output_config={
                    "format": {"type": "json_schema", "schema": json_schema(type_def)},
                    "effort": self.effort,
                },
            )
        except anthropic.RateLimitError as exc:
            raise ProviderError("rate_limited") from exc
        except anthropic.APITimeoutError as exc:
            raise ProviderError("timeout") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("connection_error") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"api_error_{exc.status_code}") from exc
        except anthropic.AnthropicError as exc:
            raise ProviderError("api_error") from exc

        if response.stop_reason == "refusal":
            raise ProviderError("refusal")
        if response.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            raise ProviderError("truncated")
        # Thinking is on by default, so pick text blocks by type, never content[0].
        text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
        if not text.strip():
            raise ProviderError("empty_output")
        return parse_output(text, type_def)


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def configured(self) -> bool:
        return bool(self.api_key)

    def extract(self, image_b64: str, type_def: SheetTypeDef) -> dict:
        import openai

        client = openai.OpenAI(api_key=self.api_key, max_retries=0, timeout=self.timeout)
        try:
            response = client.responses.create(
                model=self.model,
                instructions=SYSTEM_PROMPT,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": user_prompt(type_def)},
                            {"type": "input_image", "image_url": f"data:image/jpeg;base64,{image_b64}", "detail": "high"},
                        ],
                    }
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "sheet_extraction",
                        "schema": json_schema(type_def),
                        "strict": True,
                    }
                },
                max_output_tokens=MAX_OUTPUT_TOKENS,
                store=False,
            )
        except openai.RateLimitError as exc:
            raise ProviderError("rate_limited") from exc
        except openai.APITimeoutError as exc:
            raise ProviderError("timeout") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError("connection_error") from exc
        except openai.APIStatusError as exc:
            raise ProviderError(f"api_error_{exc.status_code}") from exc
        except openai.OpenAIError as exc:
            raise ProviderError("api_error") from exc

        if response.status == "incomplete":
            raise ProviderError("truncated")
        if response.status not in (None, "completed"):
            raise ProviderError(f"status_{response.status}")
        for item in response.output or []:
            if getattr(item, "type", None) == "message":
                for part in getattr(item, "content", None) or []:
                    if getattr(part, "type", None) == "refusal":
                        raise ProviderError("refusal")
        text = response.output_text
        if not text or not text.strip():
            raise ProviderError("empty_output")
        return parse_output(text, type_def)
