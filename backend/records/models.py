import uuid

from django.conf import settings
from django.db import models

from .services.sheet_types import SHEET_TYPES


def _image_path(instance, filename):
    return f"sheets/{uuid.uuid4().hex}.jpg"


def _thumb_path(instance, filename):
    return f"thumbs/{uuid.uuid4().hex}.jpg"


class SheetRecord(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"

    class Extraction(models.TextChoices):
        PENDING = "pending", "Waiting to read"
        PROCESSING = "processing", "Reading"
        SUCCEEDED = "succeeded", "Read"
        FAILED = "failed", "Could not read"
        NOT_NEEDED = "not_needed", "Not needed"

    class Source(models.TextChoices):
        CLAUDE = "claude", "Claude"
        OPENAI = "openai", "OpenAI"
        SAMPLE = "sample", "Sample"
        MANUAL = "manual", "Entered by hand"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sheet_records")
    sheet_type = models.CharField(max_length=40, choices=[(k, v.label) for k, v in SHEET_TYPES.items()])
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    extraction_status = models.CharField(max_length=16, choices=Extraction.choices, default=Extraction.PENDING)
    extraction_error = models.CharField(max_length=300, blank=True, default="")
    extraction_meta = models.JSONField(default=dict, blank=True)
    extraction_started_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=16, choices=Source.choices, blank=True, default="")
    sheet_date = models.DateField(null=True, blank=True, db_index=True)
    title = models.CharField(max_length=200, blank=True, default="")
    title_is_custom = models.BooleanField(default=False)
    image = models.FileField(upload_to=_image_path, max_length=255)
    thumbnail = models.FileField(upload_to=_thumb_path, max_length=255, blank=True)
    extracted_data = models.JSONField(null=True, blank=True)  # Original AI output. Never edited.
    data = models.JSONField(default=dict)  # Current header and rows.
    check_options = models.JSONField(default=dict, blank=True)
    math_result = models.JSONField(null=True, blank=True)
    override_note = models.TextField(blank=True, default="")
    approved_with_issues = models.BooleanField(default=False)
    search_text = models.TextField(blank=True, default="")
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "status", "-created_at"], name="record_owner_status"),
            models.Index(fields=["owner", "sheet_type"], name="record_owner_type"),
        ]

    def __str__(self) -> str:
        return f"{self.sheet_type} {self.id}"
