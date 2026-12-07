"""History search and filters. Every query starts from the owner's records."""
from __future__ import annotations

from datetime import date

from django.db.models import F
from rest_framework.exceptions import ValidationError

from .sheet_types import SHEET_TYPES

MAX_TERMS = 8


def _parse_day(raw: str, name: str, errors: dict):
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        errors[name] = "Use a date like 2026-11-30."
        return None


def filter_records(queryset, params, *, approved_only: bool = False):
    errors: dict[str, str] = {}
    q = (params.get("q") or "").strip()[:100]
    sheet_type = (params.get("sheet_type") or "").strip()
    status = "approved" if approved_only else (params.get("status") or "").strip()
    date_from = _parse_day((params.get("date_from") or "").strip(), "date_from", errors)
    date_to = _parse_day((params.get("date_to") or "").strip(), "date_to", errors)

    if sheet_type and sheet_type not in SHEET_TYPES:
        errors["sheet_type"] = "Unknown sheet type."
    if status and status not in ("draft", "approved"):
        errors["status"] = "Status must be draft or approved."
    if date_from and date_to and date_from > date_to:
        errors["date_to"] = "The end date is before the start date."
    if errors:
        raise ValidationError(errors)

    for term in q.lower().split()[:MAX_TERMS]:
        queryset = queryset.filter(search_text__icontains=term)
    if sheet_type:
        queryset = queryset.filter(sheet_type=sheet_type)
    if status:
        queryset = queryset.filter(status=status)
    if date_from:
        queryset = queryset.filter(sheet_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(sheet_date__lte=date_to)
    return queryset.order_by(F("sheet_date").desc(nulls_last=True), "-created_at")
