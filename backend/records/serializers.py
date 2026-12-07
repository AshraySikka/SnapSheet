from __future__ import annotations

from rest_framework import serializers

from .models import SheetRecord
from .services.math_engine.common import is_number, money_str, parse_number, raw_value
from .services.sheet_types import HOURS, SHEET_TYPES, get_type
from .services.workflow import review_for


class UploadSerializer(serializers.Serializer):
    sheet_type = serializers.ChoiceField(choices=list(SHEET_TYPES))
    image = serializers.FileField(allow_empty_file=False)
    rotation = serializers.IntegerField(required=False, default=0)

    def validate_rotation(self, value: int) -> int:
        if value not in (0, 90, 180, 270):
            raise serializers.ValidationError("Rotation must be 0, 90, 180 or 270.")
        return value


class SampleSerializer(serializers.Serializer):
    sheet_type = serializers.ChoiceField(choices=list(SHEET_TYPES))


class UpdateSerializer(serializers.Serializer):
    data = serializers.JSONField(required=False)
    title = serializers.CharField(required=False, allow_blank=True, max_length=200)
    check_options = serializers.JSONField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Send data, title or check_options to update.")
        return attrs


class ApproveSerializer(serializers.Serializer):
    acknowledge_issues = serializers.BooleanField(required=False, default=False)
    override_note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")


def _iso(moment):
    return moment.isoformat() if moment else None


def key_total(record: SheetRecord) -> dict:
    type_def = get_type(record.sheet_type)
    field = type_def.header_field(type_def.key_total)
    parsed = parse_number(raw_value(((record.data or {}).get("header") or {}).get(field.key)))
    return {
        "label": field.label,
        "value": money_str(parsed) if is_number(parsed) else None,
        "unit": "hours" if field.kind == HOURS else "money",
    }


def record_summary(record: SheetRecord) -> dict:
    type_def = get_type(record.sheet_type)
    math = record.math_result or {}
    counts = math.get("counts") or {}
    return {
        "id": str(record.id),
        "sheet_type": record.sheet_type,
        "sheet_type_label": type_def.label,
        "status": record.status,
        "extraction_status": record.extraction_status,
        "source": record.source or None,
        "title": record.title,
        "sheet_date": record.sheet_date.isoformat() if record.sheet_date else None,
        "key_total": key_total(record),
        "check_status": math.get("overall"),
        "open_issues": counts.get("mismatch", 0) + counts.get("cannot_check", 0),
        "warnings": counts.get("warning", 0),
        "approved_with_issues": record.approved_with_issues,
        "thumbnail_url": f"/api/records/{record.id}/image/?variant=thumb",
        "created_at": _iso(record.created_at),
        "updated_at": _iso(record.updated_at),
        "approved_at": _iso(record.approved_at),
    }


def record_detail(record: SheetRecord) -> dict:
    payload = record_summary(record)
    extracted = record.extracted_data if isinstance(record.extracted_data, dict) else None
    payload.update(
        {
            "data": record.data,
            "extracted_data": extracted,
            "check_options": record.check_options or {},
            "math_result": record.math_result,
            "review": review_for(record),
            "override_note": record.override_note,
            "extraction_error": record.extraction_error or None,
            "extraction_provider": (record.extraction_meta or {}).get("provider"),
            "sheet_note": ((extracted or {}).get("sheet_note") or "").strip() or None,
            "revision": record.revision,
            "image_url": f"/api/records/{record.id}/image/",
            "preview_url": f"/api/records/{record.id}/image/?variant=preview",
        }
    )
    return payload
