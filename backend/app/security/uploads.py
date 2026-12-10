"""Image upload policy and sanitisation (Phase 2: implemented).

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



# ---- Phase 2: decoding, decompression-bomb protection, metadata stripping, resizing -------------------------
MAX_PIXELS = 25_000_000  # reject anything larger (decompression bombs); typical phone screenshots are < 5 MP
MAX_SIDE_FOR_MODEL = 1600


@dataclass(frozen=True)
class SanitizedImage:
    data: bytes
    mime_type: str
    width: int
    height: int
    original_bytes: int


def sanitize_image(data: bytes) -> SanitizedImage:
    """Validate by content, decode safely, drop ALL metadata (EXIF/GPS/ICC/text chunks) by re-encoding from pixel
    data, and downscale so the longest side is at most MAX_SIDE_FOR_MODEL."""
    import io
    import warnings

    from PIL import Image, ImageOps

    accepted = validate_image(data)
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                if probe.width * probe.height > MAX_PIXELS:
                    raise UploadRejected("Image dimensions are too large.")
                probe.verify()
            with Image.open(io.BytesIO(data)) as img:
                # Release review §7 (memory): JPEG decoders can decode directly at a reduced scale (DCT scaling);
                # ask for >= the model size so quality is unchanged while a 12 MP photo needs ~1/4 of the memory.
                img.draft("RGB", (MAX_SIDE_FOR_MODEL, MAX_SIDE_FOR_MODEL))
                img.load()
                img.thumbnail((MAX_SIDE_FOR_MODEL, MAX_SIDE_FOR_MODEL))  # shrink BEFORE the copies below
                img = ImageOps.exif_transpose(img)  # apply orientation, then discard EXIF
                img = img.convert("RGB")
    except UploadRejected:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise UploadRejected("Image dimensions are too large.") from e
    except Exception as e:  # noqa: BLE001 — malformed/truncated files
        raise UploadRejected("The image could not be read.") from e
    img.thumbnail((MAX_SIDE_FOR_MODEL, MAX_SIDE_FOR_MODEL))
    clean = Image.new("RGB", img.size)
    clean.paste(img)  # fresh image: no info dict, no EXIF, no ICC profile carried over
    out = io.BytesIO()
    clean.save(out, format="JPEG", quality=88, optimize=True)
    return SanitizedImage(data=out.getvalue(), mime_type="image/jpeg", width=clean.width, height=clean.height,
                          original_bytes=accepted.size)
