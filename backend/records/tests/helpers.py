import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

User = get_user_model()
KEEP = object()


def png_bytes(size=(320, 200), color=(250, 250, 245)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


def upload(name="sheet.png", content=None, content_type="image/png"):
    return SimpleUploadedFile(name, content if content is not None else png_bytes(), content_type=content_type)


class APITestBase(TestCase):
    """Fresh media folder and throttle cache for every test class."""

    @classmethod
    def setUpClass(cls):
        cls._media = tempfile.mkdtemp(prefix="snapsheet-test-media-")
        cls._override = override_settings(MEDIA_ROOT=cls._media, ANTHROPIC_API_KEY="", OPENAI_API_KEY="")
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="owner@example.com", email="owner@example.com", password="correct horse battery")
        self.other = User.objects.create_user(username="other@example.com", email="other@example.com", password="correct horse battery")
        self.client = APIClient()
        self.client.force_authenticate(user=None)
        self.client.force_login(self.user)
        self.other_client = APIClient()
        self.other_client.force_login(self.other)

    def sample(self, sheet_type="restaurant_tip_split", client=None):
        response = (client or self.client).post("/api/records/sample/", {"sheet_type": sheet_type}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def patch(self, record_id, payload, client=None):
        return (client or self.client).patch(f"/api/records/{record_id}/", payload, format="json")

    def approve(self, record_id, client=None, **body):
        return (client or self.client).post(f"/api/records/{record_id}/approve/", body, format="json")

    @staticmethod
    def set_cell(data, row_index, field, value=KEEP, **changes):
        cell = data["header"][field] if row_index is None else data["rows"][row_index]["cells"][field]
        if value is not KEEP:
            cell["value"] = value
        cell.update(changes)
        return data
