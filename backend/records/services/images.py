"""Photo handling.

Uploads are validated by decoding them, not by file extension. The stored
copy has EXIF orientation applied and every bit of metadata removed (EXIF,
GPS location, XMP, ICC), because it is rebuilt from raw pixels.
"""
from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 64_000_000
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF"}
THUMB_EDGE = 480
PREVIEW_EDGE = 1600

# Claude's high-resolution image tier: up to 2576 px on the long edge and up to
# 4784 visual tokens, where one token covers a 28 x 28 px patch. Larger images
# are downscaled by the API, so we resize once here with a good filter.
AI_MAX_EDGE = 2576
AI_PATCH = 28
AI_MAX_PATCHES = 4784
AI_MAX_BYTES = 3_500_000  # Base64 adds a third, so this stays under the 5 MB per-image limit.


class ImageError(ValueError):
    """Raised with a message that is safe to show the user."""


@dataclass
class ProcessedImage:
    full: bytes
    thumb: bytes
    width: int
    height: int


def _open_and_decode(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise ImageError("Use a JPG, PNG, WEBP or HEIC photo.")
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise ImageError("This photo has too many pixels. Try a smaller photo.")
        image = Image.open(io.BytesIO(data))
        image.load()  # Full decode. Broken or truncated files fail here.
        return image
    except ImageError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageError("This photo has too many pixels. Try a smaller photo.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError) as exc:
        raise ImageError("This file is not a photo we can read. Use a JPG, PNG, WEBP or HEIC photo.") from exc


_ROTATIONS = {
    90: Image.Transpose.ROTATE_270,  # Clockwise 90.
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_90,  # Clockwise 270.
}


def _normalize(image: Image.Image, rotation: int) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    if rotation:
        image = image.transpose(_ROTATIONS[rotation])
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        image = flat
    elif image.mode != "RGB":
        image = image.convert("RGB")
    # Rebuild from pixels only, so no metadata can ride along.
    clean = Image.new("RGB", image.size)
    clean.paste(image)
    return clean


def _jpeg(image: Image.Image, quality: int) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def _fit(image: Image.Image, max_edge: int) -> Image.Image:
    width, height = image.size
    scale = max_edge / max(width, height)
    if scale >= 1:
        return image
    return image.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)


def process_bytes(data: bytes, rotation: int = 0) -> ProcessedImage:
    if rotation not in (0, 90, 180, 270):
        raise ImageError("Rotation must be 0, 90, 180 or 270 degrees.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageError("Photos must be 10 MB or smaller.")
    original = _open_and_decode(data)
    try:
        clean = _normalize(original, rotation)
    finally:
        original.close()
    return ProcessedImage(
        full=_jpeg(clean, 90),
        thumb=_jpeg(_fit(clean, THUMB_EDGE), 80),
        width=clean.width,
        height=clean.height,
    )


def process_upload(upload, rotation: int = 0) -> ProcessedImage:
    if upload.size is not None and upload.size > MAX_UPLOAD_BYTES:
        raise ImageError("Photos must be 10 MB or smaller.")
    data = upload.read(MAX_UPLOAD_BYTES + 1)
    return process_bytes(data, rotation)


def ai_dimensions(width: int, height: int) -> tuple[int, int]:
    """Largest size within Claude's long-edge and visual-token limits."""
    scale = min(1.0, AI_MAX_EDGE / max(width, height))
    while True:
        w = max(1, int(width * scale))
        h = max(1, int(height * scale))
        if math.ceil(w / AI_PATCH) * math.ceil(h / AI_PATCH) <= AI_MAX_PATCHES:
            return w, h
        scale *= 0.99


def ai_jpeg_base64(file_field) -> str:
    """JPEG copy for the AI: no larger than 2576 px on the long edge."""
    with file_field.open("rb") as handle:
        data = handle.read()
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGB")
        size = ai_dimensions(*image.size)
        if size != image.size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        payload = b""
        for quality in (85, 75, 65, 55):
            payload = _jpeg(image, quality)
            if len(payload) <= AI_MAX_BYTES:
                break
    return base64.b64encode(payload).decode("ascii")


def preview_jpeg(file_field, max_edge: int = PREVIEW_EDGE) -> bytes:
    with file_field.open("rb") as handle:
        with Image.open(handle) as image:
            image.draft("RGB", (max_edge, max_edge))
            image = image.convert("RGB")
            return _jpeg(_fit(image, max_edge), 82)
