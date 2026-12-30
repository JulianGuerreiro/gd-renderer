"""Detect and repair font metadata and bytecode."""

import hashlib
import io
import logging
from pathlib import Path
from typing import Any, cast

import fontTools
import skia
from fontTools.ttLib import TTFont

from ..io.output import write_bytes

logger = logging.getLogger(__name__)


def _flag_italic_if_unmarked(typeface, font_bytes, font_entry):
    """Set the italic flags of a face that the font manifest calls italic but the file does not.

    Skia picks faces by the flags in the file, so it would otherwise draw a slanted copy of
    the upright face, whose wider advances can change the wrapping. This affects Vollkorn
    Italic and Bold Italic. Returns the typeface and its bytes.
    """
    if "italic" not in str(font_entry.get("fontStyle", "")) or typeface.isItalic():
        return typeface, font_bytes
    try:
        tt = TTFont(io.BytesIO(bytes(font_bytes)))
        # fontTools creates these table attributes dynamically while decoding.
        os2 = cast(Any, tt["OS/2"])
        head = cast(Any, tt["head"])
        os2.fsSelection = (os2.fsSelection | 0x01) & ~0x40
        head.macStyle |= 0x02
        buf = io.BytesIO()
        tt.save(buf)
        fixed_bytes = buf.getvalue()
        fixed = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(fixed_bytes))
        if fixed is not None and fixed.isItalic():
            logger.info(
                "Flagged %r as italic, as the font manifest says it is.", typeface.getFamilyName()
            )
            return fixed, fixed_bytes
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to flag %r as italic: %s", typeface.getFamilyName(), exc)
    return typeface, font_bytes


# Text measured to detect broken hinting in _dehint_if_broken.
_HINT_PROBE = "Hamburgefonstiv 0123"


def _repaired_font_path(directory: Path, original: bytes) -> Path:
    # Bump the revision when the repair algorithm changes.
    key = hashlib.sha256(f"dehint-v1:{fontTools.__version__}\0".encode())
    key.update(original)
    return directory / f"{key.hexdigest()}.font"


def _read_repaired_font(path: Path):
    try:
        contents = path.read_bytes()
        digest, data = contents[:32], contents[32:]
        if data and hashlib.sha256(data).digest() == digest:
            return skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(data))
    except OSError as exc:
        logger.debug("Unable to read repaired font cache %s: %s", path, exc)
    return None


def _write_repaired_font(path: Path, data: bytes) -> None:
    try:
        write_bytes(path, hashlib.sha256(data).digest() + data)
    except OSError as exc:
        logger.debug("Unable to write repaired font cache %s: %s", path, exc)


def _dehint_if_broken(typeface, font_bytes, repair_cache_dir: Path | None = None):
    """Strip the hinting from a face whose hinting bytecode is broken.

    A few Crello fonts (Sunday, Kumar One, Kumar One Outline) have TrueType bytecode that
    collapses every glyph advance to zero under kNormal hinting, Skia's default for
    ``skia.Font``, so their text is invisible. Their advance tables are correct, so removing
    the bytecode fixes them. Other fonts are returned unchanged.
    """
    try:
        hinted = skia.Font(typeface, 64.0)
        hinted.setHinting(skia.FontHinting.kNormal)
        hinted.setSubpixel(True)
        plain = skia.Font(typeface, 64.0)
        plain.setHinting(skia.FontHinting.kNone)
        w_hinted = hinted.measureText(_HINT_PROBE)
        w_plain = plain.measureText(_HINT_PROBE)
    except RuntimeError:
        return typeface
    if not (w_plain > 1.0 and w_hinted < 0.2 * w_plain):
        return typeface

    cache_path = None
    if repair_cache_dir is not None:
        cache_path = _repaired_font_path(repair_cache_dir, font_bytes)
        cached = _read_repaired_font(cache_path)
        if cached is not None:
            return cached

    name = typeface.getFamilyName()
    try:
        tt = TTFont(io.BytesIO(bytes(font_bytes)))
        for tbl in ("fpgm", "prep", "cvt "):
            if tbl in tt:
                del tt[tbl]
        if "glyf" in tt:
            glyf = tt["glyf"]
            for glyph_name in tt.getGlyphOrder():
                glyph = glyf[glyph_name]
                if hasattr(glyph, "program"):
                    glyph.program.fromBytecode(b"")
        if "maxp" in tt:
            for fld in (
                "maxZones",
                "maxTwilightPoints",
                "maxStorage",
                "maxFunctionDefs",
                "maxInstructionDefs",
                "maxStackElements",
                "maxSizeOfInstructions",
            ):
                if hasattr(tt["maxp"], fld):
                    setattr(tt["maxp"], fld, 0)
        buf = io.BytesIO()
        tt.save(buf)
        fixed_bytes = buf.getvalue()
        fixed = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(fixed_bytes))
        if fixed is not None:
            if cache_path is not None:
                _write_repaired_font(cache_path, fixed_bytes)
            logger.info(
                "De-hinted %r (broken TrueType bytecode zeroed advances under kNormal).", name
            )
            return fixed
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to de-hint %r: %s", name, exc)
    return typeface
