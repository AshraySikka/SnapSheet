"""Strict output schema per sheet type, plus Pydantic validation.

No union types on purpose. Claude structured outputs allow at most 16
parameters with anyOf or type arrays per request, and a nullable value plus a
nullable note on every cell would need up to 27 for the trades sheet. So the
AI returns an empty string for a blank cell, and the server stores it as null.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator

from ..sheet_types import SheetTypeDef

CONFIDENCE_LEVELS = ("high", "medium", "low")


def _cell_schema(label: str, help_text: str) -> dict:
    return {
        "type": "object",
        "description": f"{label}. {help_text}",
        "properties": {
            "value": {"type": "string", "description": "What is written. Empty string when blank or unreadable."},
            "confidence": {"type": "string", "enum": list(CONFIDENCE_LEVELS)},
            "note": {"type": "string", "description": "Short reason when confidence is medium or low. Empty otherwise."},
        },
        "required": ["value", "confidence", "note"],
        "additionalProperties": False,
    }


def json_schema(type_def: SheetTypeDef) -> dict:
    return {
        "type": "object",
        "properties": {
            "header": {
                "type": "object",
                "properties": {f.key: _cell_schema(f.label, f.ai_help) for f in type_def.header},
                "required": type_def.header_keys,
                "additionalProperties": False,
            },
            "rows": {
                "type": "array",
                "description": "One item per filled line on the sheet, top to bottom. No total lines.",
                "items": {
                    "type": "object",
                    "properties": {f.key: _cell_schema(f.label, f.ai_help) for f in type_def.row},
                    "required": type_def.row_keys,
                    "additionalProperties": False,
                },
            },
            "sheet_note": {
                "type": "string",
                "description": "One short note about the whole photo for the reviewer, or empty.",
            },
        },
        "required": ["header", "rows", "sheet_note"],
        "additionalProperties": False,
    }


class AICell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str = Field(max_length=1000)
    confidence: Literal["high", "medium", "low"]
    note: str = Field(max_length=1000)

    @field_validator("confidence", mode="before")
    @classmethod
    def _lower(cls, value):
        # Structured outputs do not guarantee enum casing.
        return value.strip().lower() if isinstance(value, str) else value


_MODELS: dict[str, type[BaseModel]] = {}


def output_model(type_def: SheetTypeDef) -> type[BaseModel]:
    if type_def.key not in _MODELS:
        config = ConfigDict(extra="forbid")
        name = "".join(part.title() for part in type_def.key.split("_"))
        header = create_model(f"{name}Header", __config__=config, **{f.key: (AICell, ...) for f in type_def.header})
        row = create_model(f"{name}Row", __config__=config, **{f.key: (AICell, ...) for f in type_def.row})
        _MODELS[type_def.key] = create_model(
            f"{name}Extraction",
            __config__=config,
            header=(header, ...),
            rows=(list[row], Field(max_length=300)),
            sheet_note=(str, Field(max_length=1000)),
        )
    return _MODELS[type_def.key]


def validate_output(type_def: SheetTypeDef, payload) -> dict:
    """Raise pydantic.ValidationError if the payload does not match the schema."""
    return output_model(type_def).model_validate(payload).model_dump()
