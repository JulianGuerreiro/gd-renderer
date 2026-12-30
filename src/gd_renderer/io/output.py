"""Atomic output shared by document and image exporters."""

import stat
from pathlib import Path
from tempfile import TemporaryDirectory

import skia

from .png_encode import default_encoder

# Output suffixes and their Skia encoders, used at quality 100.
IMAGE_FORMATS = {".png": skia.kPNG, ".webp": skia.kWEBP}


def write_image(path: Path, image: skia.Image) -> None:
    """Encode ``image`` in the format named by the suffix of ``path`` and write it atomically."""
    fmt = IMAGE_FORMATS[path.suffix.lower()]
    if fmt == skia.kPNG and image.colorSpace() is None:
        encoder = default_encoder()
        if encoder is not None:
            try:
                payload = encoder.encode(image)
            except (ValueError, RuntimeError, BufferError):
                pass  # Unsupported raster or native failure. Retry with Skia.
            else:
                write_bytes(path, payload)
                return
    data = image.encodeToData(fmt, 100)
    if data is None:
        raise RuntimeError(f"Could not encode {path}")
    write_bytes(path, bytes(data))


def write_bytes(path: Path, data: bytes) -> None:
    """Replace atomically, retaining existing access bits or using the current umask."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = path.lstat().st_mode
        mode = existing & 0o777 if stat.S_ISREG(existing) else None
    except FileNotFoundError:
        mode = None

    # A private directory keeps partial data private while open applies the live umask.
    with TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / "output"
        with temp.open("xb") as stream:
            stream.write(data)
        if mode is not None:
            temp.chmod(mode)
        temp.replace(path)
