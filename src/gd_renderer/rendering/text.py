"""Resolve inherited text styles and translate them into Skia styles."""

import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

import skia

from ..elements import Text, _color


@dataclass(frozen=True, slots=True)
class ResolvedSpan:
    content: str
    families: tuple[str, ...]
    font_size: float
    color: int
    weight: int
    italic: bool
    letter_spacing: float

    def glyph_size(self, integer: bool) -> float:
        # A positive fractional size must never truncate to a zero-sized glyph.
        return max(1, int(self.font_size)) if integer else self.font_size

    def style(self, spacing: float, integer: bool) -> skia.textlayout.TextStyle:
        style = skia.textlayout.TextStyle()
        style.setFontFamilies(self.families)
        size = self.glyph_size(integer)
        style.setFontSize(size)
        style.setColor(self.color)
        style.setFontStyle(_font_style(self.weight, self.italic))
        style.setLetterSpacing(self.letter_spacing)
        # Half-leading distributes extra line height evenly. Preserve fractional pitch
        # even when the glyph size is truncated.
        style.setHeightOverride(True)
        style.setHalfLeading(True)
        style.setHeight(spacing * (self.font_size / size))
        return style


DEFAULT_FAMILIES = ("Inter", "Noto Sans", "Helvetica", "Arial")


def resolve_spans(
    element: Text,
    resolve_family: Callable[[str], str] = str,
    defaults: tuple[str, ...] = DEFAULT_FAMILIES,
) -> list[ResolvedSpan]:
    """Resolve only nonempty runs, preserving explicit zero and false overrides."""

    def families(name):
        family = resolve_family(name)
        return (family,) if family else defaults

    if isinstance(element.content, str):
        if not element.content:
            return []
        return [
            ResolvedSpan(
                element.content,
                families(element.font_family),
                element.font_size,
                _color(element.color),
                element.weight,
                element.italic,
                element.letter_spacing,
            )
        ]
    return [
        ResolvedSpan(
            run.content,
            families(element.font_family if run.font_family is None else run.font_family),
            run.font_size or element.font_size,
            _color(run.color or element.color),
            run.weight or element.weight,
            element.italic if run.italic is None else run.italic,
            element.letter_spacing if run.letter_spacing is None else run.letter_spacing,
        )
        for run in element.content
        if run.content
    ]


def _font_style(weight, italic):
    slant = skia.FontStyle.Slant
    return skia.FontStyle(
        weight,
        skia.FontStyle.Width.kNormal_Width,
        slant.kItalic_Slant if italic else slant.kUpright_Slant,
    )


def coverage_checker(manager):
    """Cache character coverage for one revision of the renderer's font manager."""

    @lru_cache(maxsize=512)
    def faces(families, weight, italic):
        style = _font_style(weight, italic)
        matches = [face for family in families if (face := manager.matchFamilyStyle(family, style))]
        # SkParagraph uses the manager's default face only if no family matched.
        if not matches:
            default = manager.matchFamilyStyle("sans-serif", style) or manager.legacyMakeTypeface(
                "", style
            )
            if default:
                matches.append(default)
        return matches

    @lru_cache(maxsize=16384)
    def covered(families, weight, italic, char):
        cp = ord(char)
        # Shaping controls and variation selectors need no independent glyph.
        if (
            char.isspace()
            or unicodedata.category(char) in ("Cc", "Cf")
            or 0xFE00 <= cp <= 0xFE0F
            or 0xE0100 <= cp <= 0xE01EF
        ):
            return True
        if any(face.unicharToGlyph(cp) for face in faces(families, weight, italic)):
            return True
        fallback = manager.matchFamilyStyleCharacter("", _font_style(weight, italic), ["und"], cp)
        return bool(
            fallback
            and fallback.getFamilyName() not in (".LastResort", "LastResort")
            and fallback.unicharToGlyph(cp)
        )

    def missing(spans):
        result = set()
        for span in spans:
            families = span.families
            result.update(
                char
                for char in set(span.content)
                if not covered(families, span.weight, span.italic, char)
            )
        return result

    return missing
