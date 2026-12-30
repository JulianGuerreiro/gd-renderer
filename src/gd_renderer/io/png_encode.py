"""Optional lossless PNG encoder for untagged raster output."""

import ctypes
import os
import platform
import sys
from functools import cache
from pathlib import Path

import skia


class FastPngEncoder:
    def __init__(self, library: Path) -> None:
        # Resolve the filename explicitly so the loader never searches for a bare name.
        native = ctypes.CDLL(str(library.resolve(strict=True)))
        self._capacity = native.gd_png_capacity
        self._capacity.argtypes = (ctypes.c_size_t, ctypes.c_size_t)
        self._capacity.restype = ctypes.c_size_t
        self._encode = native.gd_png_encode
        self._encode.argtypes = (
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
        )
        self._encode.restype = ctypes.c_size_t
        self._encode_raster = getattr(native, "gd_png_encode_raster", None)
        if self._encode_raster is not None:
            self._encode_raster.argtypes = self._encode.argtypes + (ctypes.c_bool, ctypes.c_bool)
            self._encode_raster.restype = ctypes.c_size_t

    def encode(self, image: skia.Image) -> bytes:
        if image.colorSpace() is not None:
            # Skia preserves the embedded color profile.
            data = image.encodeToData(skia.kPNG, 100)
            if data is None:
                raise RuntimeError("Could not encode color-managed PNG")
            return bytes(data)

        width, height = image.width(), image.height()
        capacity = self._capacity(width, height)
        if not capacity:
            raise RuntimeError(f"Unsupported PNG dimensions {width}×{height}")
        output = ctypes.create_string_buffer(capacity)
        size = self._try_encode_raster(image, output, capacity)
        if 0 < size <= capacity:
            return ctypes.string_at(output, size)

        rgba = image.toarray(
            colorType=skia.ColorType.kRGBA_8888_ColorType,
            alphaType=skia.AlphaType.kUnpremul_AlphaType,
        )
        size = self._encode(rgba.ctypes.data, width, rgba.strides[0], height, output, capacity)
        if not 0 < size <= capacity:
            raise RuntimeError(f"Could not encode PNG at {width}×{height}")
        return ctypes.string_at(output, size)

    def _try_encode_raster(self, image: skia.Image, output, capacity: int) -> int:
        pixel_format = image.colorType()
        if self._encode_raster is None or pixel_format not in (
            skia.ColorType.kRGBA_8888_ColorType,
            skia.ColorType.kBGRA_8888_ColorType,
        ):
            return 0
        alpha_type = image.alphaType()
        if alpha_type not in (
            skia.AlphaType.kOpaque_AlphaType,
            skia.AlphaType.kUnpremul_AlphaType,
            skia.AlphaType.kPremul_AlphaType,
        ):
            return 0
        pixmap = skia.Pixmap()
        if not image.peekPixels(pixmap):
            return 0
        pixels = memoryview(pixmap)
        if not pixels.c_contiguous or pixels.readonly:
            return 0
        # The image retains the pixel storage throughout this synchronous call.
        address = ctypes.addressof(ctypes.c_ubyte.from_buffer(pixels))
        return self._encode_raster(
            address,
            image.width(),
            pixmap.rowBytes(),
            image.height(),
            output,
            capacity,
            pixel_format == skia.ColorType.kBGRA_8888_ColorType,
            alpha_type == skia.AlphaType.kPremul_AlphaType,
        )


def default_encoder() -> FastPngEncoder | None:
    """Prefer the locally installed bridge unless the caller requests Skia."""
    if os.environ.get("GD_RENDERER_PNG_ENCODER") == "skia":
        return None
    return _installed_encoder()


@cache
def _installed_encoder() -> FastPngEncoder | None:
    target = f"{platform.system()}-{platform.machine()}"
    library = Path(sys.prefix) / "lib" / "gd_renderer" / f"fpnge-{target}.so"
    try:
        if not library.is_file():
            return None
        if target == "Linux-x86_64":
            if "sse4_1" not in Path("/proc/cpuinfo").read_text().split():
                return None
        elif target != "Darwin-arm64":
            return None
        return FastPngEncoder(library)
    except (OSError, AttributeError):
        # A missing dependency, wrong architecture or incomplete bridge is optional.
        return None
