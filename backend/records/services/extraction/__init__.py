"""AI extraction with Claude first and OpenAI as the fallback."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from django.conf import settings

from ..sheet_types import SheetTypeDef
from .providers import ClaudeProvider, OpenAIProvider, Provider, ProviderError

logger = logging.getLogger("records")

NOT_CONFIGURED_MESSAGE = "AI reading is not set up yet (no API key on the server). You can enter the data by hand."
FAILED_MESSAGE = "We could not read this photo. Your photo is saved. Try again, or enter the data by hand."
NO_ROWS_MESSAGE = "We could not find any rows on this sheet. Check the sheet type or try a clearer photo. Your photo is saved."
BUSY_MESSAGE = "The AI service is busy right now. Your photo is saved. Try again in a minute."


@dataclass
class ExtractionOutcome:
    ok: bool
    provider: str | None = None
    model: str | None = None
    raw: dict | None = None
    code: str = ""
    message: str = ""
    attempts: list = field(default_factory=list)


def default_providers() -> list[Provider]:
    return [
        ClaudeProvider(settings.ANTHROPIC_API_KEY, settings.CLAUDE_VISION_MODEL, settings.CLAUDE_EFFORT, settings.AI_TIMEOUT_SECONDS),
        OpenAIProvider(settings.OPENAI_API_KEY, settings.OPENAI_VISION_MODEL, settings.AI_TIMEOUT_SECONDS),
    ]


def run_extraction(
    load_image_b64: Callable[[], str],
    type_def: SheetTypeDef,
    providers: list[Provider] | None = None,
    record_id=None,
) -> ExtractionOutcome:
    providers = default_providers() if providers is None else providers
    if not any(p.configured() for p in providers):
        return ExtractionOutcome(
            ok=False,
            code="not_configured",
            message=NOT_CONFIGURED_MESSAGE,
            attempts=[{"provider": p.name, "reason": "not_configured"} for p in providers],
        )

    image_b64 = load_image_b64()
    attempts: list[dict] = []
    for provider in providers:
        if not provider.configured():
            attempts.append({"provider": provider.name, "reason": "not_configured"})
            continue
        try:
            raw = provider.extract(image_b64, type_def)
        except ProviderError as exc:
            attempts.append({"provider": provider.name, "reason": exc.reason})
            logger.warning("Extraction attempt failed: provider=%s reason=%s record=%s", provider.name, exc.reason, record_id)
            continue
        except Exception as exc:  # A bug in provider code still falls back.
            attempts.append({"provider": provider.name, "reason": "unexpected_error"})
            logger.error("Extraction attempt crashed: provider=%s error=%s record=%s", provider.name, type(exc).__name__, record_id)
            continue
        if attempts:
            reasons = ", ".join(f"{a['provider']}={a['reason']}" for a in attempts)
            logger.warning("Extraction used fallback: provider=%s after %s record=%s", provider.name, reasons, record_id)
        return ExtractionOutcome(ok=True, provider=provider.name, model=provider.model, raw=raw, attempts=attempts)

    reasons = {a["reason"] for a in attempts} - {"not_configured"}
    if reasons == {"no_rows"}:
        code, message = "no_rows", NO_ROWS_MESSAGE
    elif reasons == {"rate_limited"}:
        code, message = "busy", BUSY_MESSAGE
    else:
        code, message = "failed", FAILED_MESSAGE
    return ExtractionOutcome(ok=False, code=code, message=message, attempts=attempts)
