"""Image upload policy (contract for Phase 2 multipart uploads; Phase 1 accepts no files).

Validation is by magic bytes, not by the client-declared MIME type or file extension. Accepted images
must later be re-encoded (which also strips EXIF/GPS metadata) before any external inference.
"""
from __future__ import annotations

from dataclasses import dataclass

MAX_IMAGES_PER_ANALYSIS = 6
MAX_IMAGE_BYTES = 5 * 1024 * 1024
_SIGNATURES: tuple[tuple[str, bytes, int], ...] = (
    ("image/jpeg", b"\xff\xd8\xff", 0),
    ("image/png", b"\x89PNG\r\n\x1a\n", 0),
    ("image/webp", b"WEBP", 8),  # RIFF....WEBP
)


class UploadRejected(ValueError):
    pass


@dataclass(frozen=True)
class AcceptedImage:
    mime_type: str
    size: int


def sniff_image_type(data: bytes) -> str | None:
    for mime, sig, offset in _SIGNATURES:
        if data[offset: offset + len(sig)] == sig and (mime != "image/webp" or data[:4] == b"RIFF"):
            return mime
    return None


def validate_image(data: bytes) -> AcceptedImage:
    if not data:
        raise UploadRejected("Empty file.")
    if len(data) > MAX_IMAGE_BYTES:
        raise UploadRejected(f"Image exceeds {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    mime = sniff_image_type(data)
    if mime is None:
        raise UploadRejected("Only JPEG, PNG and WebP images are accepted.")
    return AcceptedImage(mime_type=mime, size=len(data))


def validate_image_batch(files: list[bytes]) -> list[AcceptedImage]:
    if len(files) > MAX_IMAGES_PER_ANALYSIS:
        raise UploadRejected(f"At most {MAX_IMAGES_PER_ANALYSIS} images per analysis.")
    return [validate_image(f) for f in files]
