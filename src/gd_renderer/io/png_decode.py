"""Optional Wuffs PNG decoder with Skia's pixel format and color profile."""

import ctypes
import os
import sys
from functools import cache
from pathlib import Path

import skia


class FastPngDecoder:
    def __init__(self, library: Path) -> None:
        self.library = library.resolve(strict=True)
        native = ctypes.CDLL(str(self.library))
        self._decode = native.gd_decode_png
        self._decode.argtypes = (
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_bool,
            ctypes.c_bool,
        )
        self._decode.restype = ctypes.c_bool

    def decode(self, data: bytes, encoded: skia.Image) -> skia.Image | None:
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return None

        color_type = encoded.colorType()
        gray = color_type == skia.ColorType.kGray_8_ColorType
        bgra = color_type == skia.ColorType.kBGRA_8888_ColorType
        if not gray and not bgra and color_type != skia.ColorType.kRGBA_8888_ColorType:
            return None
        width, height = encoded.width(), encoded.height()
        if width * height > 64_000_000:
            return None

        info = skia.ImageInfo.Make(
            width, height, color_type, encoded.alphaType(), encoded.refColorSpace()
        )
        bitmap = skia.Bitmap()
        if not bitmap.tryAllocPixels(info):
            return None

        pixels = bitmap.getPixels()
        address = ctypes.addressof(ctypes.c_ubyte.from_buffer(pixels))
        if not self._decode(data, len(data), address, pixels.nbytes, width, height, bgra, gray):
            return None
        bitmap.setImmutable()
        return skia.Image.MakeFromBitmap(bitmap)


@cache
def _installed_decoder() -> FastPngDecoder | None:
    library = Path(sys.prefix) / "lib" / "gd_renderer" / "wuffs.so"
    try:
        return FastPngDecoder(library)
    except (OSError, AttributeError):
        return None


def default_decoder() -> FastPngDecoder | None:
    """Use the installed bridge unless the caller requests Skia."""
    if os.environ.get("GD_RENDERER_PNG_DECODER") == "skia":
        return None
    return _installed_decoder()


def decode_image(data: bytes, decoder: FastPngDecoder | None = None) -> skia.Image | None:
    encoded = skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(data))
    if encoded is None:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        if decoder is None:
            decoder = default_decoder()
        if decoder is not None:
            raster = decoder.decode(data, encoded)
            if raster is not None:
                return raster
    return encoded.makeRasterImage()


def load_image(source: str | Path | bytes) -> skia.Image:
    """Load an image from a file path or encoded bytes for use in an Image element.

    Eligible PNGs use Wuffs when installed. Skia handles other images.
    Raises ValueError if the image cannot be decoded.
    """
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    image = decode_image(data)
    if image is None:
        raise ValueError("Cannot decode image")
    return image
