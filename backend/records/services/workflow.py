"""Record workflows: create, read with AI, edit, approve and delete.

Views call these functions and stay thin.
"""
from __future__ import annotations

from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import SheetRecord
from . import images, samples
from .data import (
    auto_title,
    clean_check_options,
    clean_data,
    empty_data,
    ingest_extraction,
    review_state,
    search_text,
    sheet_date_of,
)
from .extraction import FAILED_MESSAGE, ExtractionOutcome, run_extraction
from .math_engine import run_checks
from .sheet_types import get_type

Status = SheetRecord.Status
Extraction = SheetRecord.Extraction
Source = SheetRecord.Source

STALE_EXTRACTION = timedelta(minutes=3)
EDITABLE_EXTRACTION = (Extraction.SUCCEEDED, Extraction.NOT_NEEDED)


class Conflict(Exception):
    """The record is not in a state that allows this action."""


class ApprovalBlocked(Exception):
    def __init__(self, code: str, message: str, blockers: list, record: SheetRecord) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.blockers = blockers
        self.record = record


def refresh_derived(record: SheetRecord) -> None:
    """Recompute math, date, title and search text from the current data."""
    type_def = get_type(record.sheet_type)
    if not isinstance(record.data, dict) or not record.data:
        record.data = empty_data(type_def)
    record.math_result = run_checks(record.sheet_type, record.data, record.check_options or {})
    record.sheet_date = sheet_date_of(record.data)
    if not record.title_is_custom:
        record.title = auto_title(type_def, record.data, record.source == Source.SAMPLE)
    record.search_text = search_text(type_def, record.data, record.title)


def review_for(record: SheetRecord) -> dict:
    return review_state(get_type(record.sheet_type), record.data or {}, record.extracted_data, record.math_result)


def _save_with_files(record: SheetRecord, processed: images.ProcessedImage) -> None:
    record.image.save("photo.jpg", ContentFile(processed.full), save=False)
    record.thumbnail.save("thumb.jpg", ContentFile(processed.thumb), save=False)
    try:
        record.save()
    except Exception:
        for stored in (record.image, record.thumbnail):
            if stored and stored.name:
                stored.storage.delete(stored.name)
        raise


def create_from_upload(owner, sheet_type: str, upload, rotation: int = 0) -> SheetRecord:
    """Save the photo first. Reading it is a separate step, so a failure never loses the photo."""
    type_def = get_type(sheet_type)
    processed = images.process_upload(upload, rotation)
    record = SheetRecord(owner=owner, sheet_type=sheet_type, extraction_status=Extraction.PENDING, data=empty_data(type_def))
    refresh_derived(record)
    _save_with_files(record, processed)
    return record


def create_sample(owner, sheet_type: str) -> SheetRecord:
    type_def = get_type(sheet_type)
    extracted = samples.sample_extraction(sheet_type, timezone.localdate())
    processed = images.process_bytes(samples.render_image(type_def, extracted))
    record = SheetRecord(
        owner=owner,
        sheet_type=sheet_type,
        source=Source.SAMPLE,
        extraction_status=Extraction.NOT_NEEDED,
        extracted_data=extracted,
        data=ingest_extraction(type_def, extracted),
    )
    refresh_derived(record)
    _save_with_files(record, processed)
    return record


def extract(record: SheetRecord, providers=None) -> tuple[SheetRecord | None, ExtractionOutcome]:
    if record.source == Source.SAMPLE:
        raise Conflict("Sample sheets are already filled in.")
    if record.status != Status.DRAFT or record.extraction_status in EDITABLE_EXTRACTION:
        raise Conflict("This sheet has already been read.")
    now = timezone.now()
    claimed = (
        SheetRecord.objects.filter(pk=record.pk, status=Status.DRAFT)
        .filter(
            Q(extraction_status__in=[Extraction.PENDING, Extraction.FAILED])
            | Q(extraction_status=Extraction.PROCESSING, extraction_started_at__lt=now - STALE_EXTRACTION)
        )
        .update(extraction_status=Extraction.PROCESSING, extraction_started_at=now, extraction_error="")
    )
    if not claimed:
        raise Conflict("This sheet is already being read. Give it a moment.")

    type_def = get_type(record.sheet_type)
    try:
        outcome = run_extraction(lambda: images.ai_jpeg_base64(record.image), type_def, providers, record_id=record.pk)
    except Exception:
        SheetRecord.objects.filter(pk=record.pk).update(
            extraction_status=Extraction.FAILED, extraction_error=FAILED_MESSAGE
        )
        raise

    with transaction.atomic():
        fresh = SheetRecord.objects.select_for_update().filter(pk=record.pk).first()
        if fresh is None:
            return None, outcome  # Deleted while it was being read.
        if outcome.ok:
            fresh.extracted_data = outcome.raw
            fresh.data = ingest_extraction(type_def, outcome.raw)
            fresh.source = outcome.provider
            fresh.extraction_status = Extraction.SUCCEEDED
            fresh.extraction_error = ""
            fresh.extraction_meta = {"provider": outcome.provider, "model": outcome.model, "attempts": outcome.attempts}
            refresh_derived(fresh)
            fresh.revision += 1
        else:
            fresh.extraction_status = Extraction.FAILED
            fresh.extraction_error = outcome.message[:300]
            fresh.extraction_meta = {"code": outcome.code, "attempts": outcome.attempts}
        fresh.save()
    return fresh, outcome


def start_manual(record: SheetRecord) -> SheetRecord:
    claimed = SheetRecord.objects.filter(
        pk=record.pk,
        status=Status.DRAFT,
        extraction_status__in=[Extraction.PENDING, Extraction.FAILED],
    ).update(extraction_status=Extraction.NOT_NEEDED, source=Source.MANUAL)
    if not claimed:
        raise Conflict("This sheet cannot switch to hand entry right now.")
    record.refresh_from_db()
    record.data = empty_data(get_type(record.sheet_type), rows=1)
    refresh_derived(record)
    record.revision += 1
    record.save()
    return record


_UNSET = object()


def update_record(record: SheetRecord, *, data=_UNSET, title=_UNSET, check_options=_UNSET) -> SheetRecord:
    type_def = get_type(record.sheet_type)
    cleaned = clean_data(type_def, data) if data is not _UNSET else _UNSET
    options = clean_check_options(type_def, check_options) if check_options is not _UNSET else _UNSET
    with transaction.atomic():
        fresh = SheetRecord.objects.select_for_update().get(pk=record.pk)
        if fresh.extraction_status not in EDITABLE_EXTRACTION:
            raise Conflict("Read the sheet first, or choose to enter it by hand.")
        if cleaned is not _UNSET:
            fresh.data = cleaned
        if options is not _UNSET:
            fresh.check_options = options
        if title is not _UNSET:
            text = (title or "").strip()[:200]
            fresh.title = text
            fresh.title_is_custom = bool(text)
        if fresh.status == Status.APPROVED:
            # Any edit sends an approved record back for review.
            fresh.status = Status.DRAFT
            fresh.approved_at = None
            fresh.approved_with_issues = False
            fresh.override_note = ""
        refresh_derived(fresh)
        fresh.revision += 1
        fresh.save()
    return fresh


def approve(record: SheetRecord, *, acknowledge: bool, note: str) -> SheetRecord:
    with transaction.atomic():
        fresh = SheetRecord.objects.select_for_update().get(pk=record.pk)
        if fresh.status == Status.APPROVED:
            return fresh
        if fresh.extraction_status not in EDITABLE_EXTRACTION:
            raise ApprovalBlocked("not_ready", "This sheet has not been read yet.", [], fresh)
        refresh_derived(fresh)  # Re-run every check on the server.
        state = review_for(fresh)
        if state["blockers"]:
            message = " ".join(b["message"] for b in state["blockers"])
            raise ApprovalBlocked(state["blockers"][0]["code"], message, state["blockers"], fresh)
        if state["needs_acknowledgement"] and not acknowledge:
            count = state["open_issues"]
            raise ApprovalBlocked(
                "needs_acknowledgement",
                f"{count} check{'s' if count != 1 else ''} did not pass. Choose Approve anyway to save it as it is.",
                [],
                fresh,
            )
        fresh.status = Status.APPROVED
        fresh.approved_at = timezone.now()
        fresh.approved_with_issues = state["needs_acknowledgement"]
        fresh.override_note = (note or "").strip()[:1000] if state["needs_acknowledgement"] else ""
        fresh.save()
    return fresh


def delete_record(record: SheetRecord) -> None:
    record.delete()  # The post_delete signal removes the photo files after commit.
