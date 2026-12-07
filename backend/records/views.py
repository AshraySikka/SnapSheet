"""HTTP layer only. Business rules live in records.services."""
from __future__ import annotations

from django.http import FileResponse, HttpResponse
from django.utils import timezone
from django.utils.http import content_disposition_header, http_date, parse_http_date_safe
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import SheetRecord
from .serializers import (
    ApproveSerializer,
    SampleSerializer,
    UpdateSerializer,
    UploadSerializer,
    record_detail,
    record_summary,
)
from .services import excel, images, search, workflow
from .services.data import DataError
from .services.images import ImageError
from .services.sheet_types import SHEET_TYPES

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_EXPORT_RECORDS = 1000


class RecordPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


def _conflict(message: str) -> Response:
    return Response({"detail": message, "code": "conflict"}, status=status.HTTP_409_CONFLICT)


def _xlsx_response(content: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(content, content_type=XLSX)
    response["Content-Disposition"] = content_disposition_header(True, filename)
    response["Cache-Control"] = "private, no-store"
    return response


class SheetTypesView(APIView):
    def get(self, request):
        return Response([definition.to_api() for definition in SHEET_TYPES.values()])


class RecordViewSet(viewsets.GenericViewSet):
    lookup_value_regex = r"[0-9a-fA-F-]{36}"
    pagination_class = RecordPagination

    def get_queryset(self):
        # Every record query is scoped to the signed-in owner. Others get 404.
        return SheetRecord.objects.filter(owner=self.request.user)

    def get_throttles(self):
        if self.action == "extract":
            self.throttle_scope = "extract"
            return [ScopedRateThrottle()]
        return []

    def list(self, request):
        queryset = search.filter_records(self.get_queryset(), request.query_params)
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response([record_summary(r) for r in page])

    def create(self, request):
        serializer = UploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            record = workflow.create_from_upload(request.user, values["sheet_type"], values["image"], values["rotation"])
        except ImageError as exc:
            raise ValidationError({"image": str(exc)}) from exc
        return Response(record_detail(record), status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        return Response(record_detail(self.get_object()))

    def partial_update(self, request, pk=None):
        record = self.get_object()
        serializer = UpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = workflow.update_record(record, **serializer.validated_data)
        except DataError as exc:
            raise ValidationError({"data": str(exc)}) from exc
        except workflow.Conflict as exc:
            return _conflict(str(exc))
        return Response(record_detail(record))

    def destroy(self, request, pk=None):
        workflow.delete_record(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"])
    def sample(self, request):
        serializer = SampleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = workflow.create_sample(request.user, serializer.validated_data["sheet_type"])
        return Response(record_detail(record), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def extract(self, request, pk=None):
        record = self.get_object()
        try:
            fresh, outcome = workflow.extract(record)
        except workflow.Conflict as exc:
            return _conflict(str(exc))
        if fresh is None:
            raise NotFound("This record was deleted.")
        if outcome.ok:
            return Response(record_detail(fresh))
        code = status.HTTP_503_SERVICE_UNAVAILABLE if outcome.code == "not_configured" else status.HTTP_502_BAD_GATEWAY
        return Response(
            {"detail": outcome.message, "code": f"extraction_{outcome.code}", "record": record_detail(fresh)},
            status=code,
        )

    @action(detail=True, methods=["post"])
    def manual(self, request, pk=None):
        record = self.get_object()
        try:
            record = workflow.start_manual(record)
        except workflow.Conflict as exc:
            return _conflict(str(exc))
        return Response(record_detail(record))

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        record = self.get_object()
        serializer = ApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = workflow.approve(
                record,
                acknowledge=serializer.validated_data["acknowledge_issues"],
                note=serializer.validated_data["override_note"],
            )
        except workflow.ApprovalBlocked as exc:
            return Response(
                {
                    "detail": exc.message,
                    "code": exc.code,
                    "blockers": exc.blockers,
                    "record": record_detail(exc.record),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(record_detail(record))

    @action(detail=True, methods=["get"])
    def image(self, request, pk=None):
        record = self.get_object()
        variant = request.query_params.get("variant", "full")
        if variant not in ("full", "preview", "thumb"):
            raise ValidationError({"variant": "Use full, preview or thumb."})
        last_modified = int(record.created_at.timestamp())
        since = parse_http_date_safe(request.headers.get("If-Modified-Since", ""))
        if since is not None and last_modified <= since:
            response = HttpResponse(status=status.HTTP_304_NOT_MODIFIED)
        else:
            try:
                if variant == "thumb" and record.thumbnail:
                    response = FileResponse(record.thumbnail.open("rb"), content_type="image/jpeg")
                elif variant == "preview":
                    response = HttpResponse(images.preview_jpeg(record.image), content_type="image/jpeg")
                else:
                    response = FileResponse(record.image.open("rb"), content_type="image/jpeg")
            except (FileNotFoundError, ValueError) as exc:
                raise NotFound("Photo not found.") from exc
        response["Cache-Control"] = "private, no-cache"
        response["Last-Modified"] = http_date(last_modified)
        response["X-Content-Type-Options"] = "nosniff"
        return response

    @action(detail=True, methods=["get"], url_path="export")
    def export_one(self, request, pk=None):
        record = self.get_object()
        if record.status != SheetRecord.Status.APPROVED:
            return _conflict("Approve this record before downloading it.")
        return _xlsx_response(excel.record_workbook(record), excel.record_filename(record))

    @action(detail=False, methods=["get"], url_path="export")
    def export_filtered(self, request):
        queryset = search.filter_records(self.get_queryset(), request.query_params, approved_only=True)
        records = list(queryset[: MAX_EXPORT_RECORDS + 1])
        if not records:
            return Response({"detail": "No approved records match these filters.", "code": "empty"}, status=status.HTTP_400_BAD_REQUEST)
        if len(records) > MAX_EXPORT_RECORDS:
            return Response(
                {"detail": f"That is more than {MAX_EXPORT_RECORDS} records. Narrow the filters.", "code": "too_many"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        filename = f"snapsheet-export-{timezone.localdate().isoformat()}.xlsx"
        return _xlsx_response(excel.batch_workbook(records), filename)
