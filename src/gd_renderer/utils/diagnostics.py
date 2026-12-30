"""Inspect the installed runtime without relying on Skia's wheel version alone."""

import platform
from importlib.metadata import PackageNotFoundError, version

import skia

from ..io.png_decode import default_decoder
from ..io.png_encode import default_encoder


def package_version() -> str:
    try:
        return version("gd-renderer")
    except PackageNotFoundError:
        return "unknown (source checkout)"


def line_height() -> float:
    """Measure two lines of 13 px text with 1.5 line spacing."""
    fonts = skia.textlayout.FontCollection()
    fonts.setDefaultFontManager(skia.FontMgr())
    style = skia.textlayout.TextStyle()
    style.setFontSize(13)
    style.setHeightOverride(True)
    style.setHalfLeading(True)
    style.setHeight(1.5)
    builder = skia.textlayout.ParagraphBuilder(
        skia.textlayout.ParagraphStyle(), fonts, skia.Unicode.ICU_Make()
    )
    builder.pushStyle(style)
    builder.addText("Ag\nAg")
    paragraph = builder.Build()
    paragraph.layout(1e6)
    return paragraph.Height / 2


def diagnostics() -> str:
    decoder = "Wuffs (Skia fallback)" if default_decoder() else "Skia"
    encoder = "FPNGE (Skia fallback)" if default_encoder() else "Skia"
    height = line_height()
    if abs(height - 19.5) <= 0.005:
        mode = "Fractional"
    elif abs(height - 20) <= 0.005:
        mode = "Rounded"
    else:
        mode = "Unexpected"
    exact = all(
        hasattr(skia.textlayout.Paragraph, name) for name in ("LineCount", "getLineNumberAt")
    )
    return (
        f"gd-renderer {package_version()}\n"
        f"Python {platform.python_version()} ({platform.system()} {platform.machine()})\n"
        f"skia-python {skia.__version__}\n\n"
        "Text layout\n"
        f"  Line heights    {mode} ({height:g} px for a 19.5 px line)\n"
        f"  Line queries    {'Available' if exact else 'Unavailable'}\n\n"
        "PNG processing\n"
        f"  Encoding        {encoder}\n"
        f"  Decoding        {decoder}"
    )
