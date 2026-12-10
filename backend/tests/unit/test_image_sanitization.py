import io

import pytest
from PIL import Image

from app.security.uploads import UploadRejected, sanitize_image


def jpeg_with_gps(size=(800, 600)) -> bytes:
    img = Image.new("RGB", size, (200, 30, 30))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"          # Make
    exif[0x0131] = "SecretSoftware-Location-42.35N"  # Software tag standing in for identifying metadata
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_metadata_is_stripped_and_image_resized():
    raw = jpeg_with_gps((3200, 2400))
    assert b"PhoneMaker" in raw
    out = sanitize_image(raw)
    assert b"PhoneMaker" not in out.data and b"SecretSoftware" not in out.data and b"Exif" not in out.data
    with Image.open(io.BytesIO(out.data)) as im:
        assert max(im.size) == 1600 and not im.getexif()


def test_decompression_bomb_rejected():
    # 1-bit PNG with a huge canvas: tiny file, enormous pixel count
    buf = io.BytesIO()
    Image.new("1", (10000, 10000)).save(buf, format="PNG")
    with pytest.raises(UploadRejected, match="too large"):
        sanitize_image(buf.getvalue())


@pytest.mark.parametrize("data", [b"\\xff\\xd8\\xff\\xe0garbage", b"\\x89PNG\\r\\n\\x1a\\n" + b"0" * 50,
                                  b"<svg/onload=alert(1)>"])
def test_malformed_or_wrong_type_rejected(data):
    with pytest.raises(UploadRejected):
        sanitize_image(data)
