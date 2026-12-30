"""Wrap, align and paint paragraphs."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from math import ceil, isfinite
from typing import Literal

import skia
from fontTools.unicodedata import script

from ..elements import Text
from .text import ResolvedSpan


@dataclass(frozen=True, kw_only=True)
class TextLayoutOptions:
    """Choose how a renderer wraps and positions text.

    Use the defaults for new designs. For imported Crello designs, :meth:`crello` changes only ``wrap_mode`` and ``crello_spacing`` unless you supply overrides.

    Parameters
    ----------
    wrap_tolerance
        Extra width for non-justified text as a fraction of box width. Use 0.02 to allow two extra pixels in a 100-pixel box.
    wrap_mode
        Use ``word`` to keep oversized words together. See :doc:`/reference/rendering` for all four modes.
    crello_spacing
        Allow extra space for letter spacing and adjust horizontal alignment to match Crello.
    line_break_policy
        Use ``auto`` to ignore line labels, ``prefer`` to try them or ``strict`` to enforce supplied labels.
    integer_font_size
        Reproduce layouts that truncate glyph sizes to whole pixels (minimum one) while keeping the original line spacing.
    trim_first_line
        Remove extra space above the first line when the source aligns text without that padding.

    Examples
    --------
    >>> from gd_renderer.rendering import Renderer, TextLayoutOptions
    >>> renderer = Renderer(text_layout=TextLayoutOptions.crello())
    """

    wrap_tolerance: float = 0.0
    wrap_mode: Literal["word", "height", "character", "none"] = "word"
    crello_spacing: bool = False
    line_break_policy: Literal["auto", "prefer", "strict"] = "auto"
    integer_font_size: bool = False
    trim_first_line: bool = False

    @classmethod
    def crello(cls, **overrides) -> "TextLayoutOptions":
        """Preserve height-aware wrapping and letter spacing for Crello designs."""
        overrides.setdefault("wrap_mode", "height")
        overrides.setdefault("crello_spacing", True)
        return cls(**overrides)

    def __post_init__(self) -> None:
        for field in ("crello_spacing", "integer_font_size", "trim_first_line"):
            if not isinstance(getattr(self, field), bool):
                raise ValueError(f"{field} must be a boolean")
        if (
            isinstance(self.wrap_tolerance, bool)
            or not isfinite(self.wrap_tolerance)
            or self.wrap_tolerance < 0
        ):
            raise ValueError("wrap_tolerance must be finite and nonnegative")
        if self.wrap_mode not in ("word", "height", "character", "none"):
            raise ValueError("wrap_mode must be 'word', 'height', 'character' or 'none'")
        if self.line_break_policy not in ("auto", "prefer", "strict"):
            raise ValueError("line_break_policy must be 'auto', 'prefer' or 'strict'")


@dataclass(slots=True)
class ParagraphBlock:
    pstyle: skia.textlayout.ParagraphStyle
    spans: list[tuple[str, skia.textlayout.TextStyle]]
    pitch: float
    letter_spacing: float
    probe_families: list[str]
    probe_font_size: float
    explicit_lines: bool = False
    mixed_sizes: bool = False
    natural_width: float = 1.0
    start: int = 0
    intrinsic: float = 0.0
    runs: tuple[ResolvedSpan, ...] = ()


# Fraction of any extra layout width to subtract from the paint origin.
_ALIGN_LEFT_FRACTION = {"center": 0.5, "right": 1.0}

# Empirical offsets in units of letter spacing for the original Crello layout.
_ALIGN_LS_CORRECTION = {"left": -0.5, "right": 1.0}

# Extra width added when a layout is widened, so that rounding cannot wrap it again.
_WORD_SAFE_MARGIN = 2.0
# Protect words in space-separated scripts. Skia handles other line breaks.
_WORD_SPLIT = re.compile(r"([\s]+|(?<=[-‐–—]))")
_WORD_SCRIPTS = {"Latn", "Cyrl", "Grek", "Arab", "Hebr", "Zinh"}


def _separator(match: re.Match) -> str:
    char = match[0]
    if script(char) in _WORD_SCRIPTS or char in "’‐–—":
        return char
    return " "


# How many lines text may exceed its box by before it counts as too tall.
_LINE_SLACK = 0.5
# A layout width so large that Skia breaks lines only at explicit "\n".
_NO_WRAP_WIDTH = 1.0e7


def _first_line_top_leading(
    block: ParagraphBlock,
    paragraph: skia.textlayout.Paragraph,
    font_collection: skia.textlayout.FontCollection,
    unicode: skia.Unicode,
) -> float:
    """The leading Skia puts above the first line, which ``trim_first_line`` removes.

    It is the paragraph's first baseline minus the baseline of the same font without a height
    override, or 0.0 if the measurement fails.
    """
    spans = block.spans
    if not spans:
        return 0.0
    try:
        # TextStyle is write-only in skia-python, so the family and size come from the block.
        # Weight and slant are left out because they do not change a family's ascent.
        natural = skia.textlayout.TextStyle()
        natural.setFontFamilies(block.probe_families)
        natural.setFontSize(block.probe_font_size)
        probe = _build_paragraph(replace(block, spans=[("A", natural)]), font_collection, unicode)
        probe.layout(_NO_WRAP_WIDTH)
        return float(paragraph.AlphabeticBaseline - probe.AlphabeticBaseline)
    except RuntimeError:
        return 0.0


def _probe_line_height(
    block: ParagraphBlock,
    font_collection: skia.textlayout.FontCollection,
    unicode: skia.Unicode,
) -> float:
    """Height of one line in this block's style, or 0.0 if the measurement fails."""
    try:
        probe = _build_paragraph(
            replace(block, spans=[("Ag", block.spans[0][1])]), font_collection, unicode
        )
        probe.layout(_NO_WRAP_WIDTH)
        return float(probe.Height)
    except RuntimeError:
        return 0.0


def _widest_word_width(
    block: ParagraphBlock,
    font_collection: skia.textlayout.FontCollection,
    unicode: skia.Unicode,
) -> float:
    """Width of the block's widest word.

    Skia's ``MinIntrinsicWidth`` is unreliable here, as it reports half the width of "by" and
    only "Kid-" for "Kid-Friendly", so each word is laid out on its own. A word that crosses a span
    boundary keeps each part's style.
    """
    return max((w for _, _, w in _word_widths(block, font_collection, unicode)), default=0.0)


def _word_widths(block, font_collection, unicode):
    words = [[]]
    starts = [0]
    offset = 0
    for text, ts in block.spans:
        if not text.isascii():
            text = re.sub(r"[^\x00-\x7f]", _separator, text)
        for i, piece in enumerate(_WORD_SPLIT.split(text)):
            offset += len(piece)
            if i % 2:
                words.append([])
                starts.append(offset)
            elif piece:
                words[-1].append((piece, ts))
    for start, word in zip(starts, words, strict=True):
        if word:
            paragraph = _build_paragraph(replace(block, spans=word), font_collection, unicode)
            paragraph.layout(_NO_WRAP_WIDTH)
            yield start, start + sum(len(t) for t, _ in word), float(paragraph.MaxIntrinsicWidth)


def _sections(text, oversized, width):
    """A section boundary supplies one line break. Preserve additional blank lines."""
    previous = 0
    for start, end, size in [*oversized, (len(text), len(text), 0)]:
        gap = text[previous:start]
        if gap.strip():
            # Remove only separators at the two artificial breaks.
            if previous:
                gap = gap.lstrip(" \t").removeprefix("\n")
            a = start - len(gap)
            if size:
                gap = gap.rstrip(" \t").removesuffix("\n")
            yield a, a + len(gap), width, False
        else:
            # Two neighboring words already occupy the first and last lines.
            blanks = gap.count("\n") + 1 - int(previous > 0) - int(size > 0)
            if blanks > 0:
                yield previous, previous + blanks - 1, width, True
        if size:
            yield start, end, size + _WORD_SAFE_MARGIN, False
        previous = end


def _section_blocks(element, runs, options, oversized, width):
    """Slice styled runs in source order, including words spanning several styles."""
    index = offset = 0
    for start, end, section_width, blank in _sections(element.text, oversized, width):
        parts = []
        while index < len(runs):
            run = runs[index]
            stop = offset + len(run.content)
            if blank and offset <= start <= stop:
                parts.append(replace(run, content="\n" * (end - start) or " "))
                break
            if stop > start:
                parts.append(
                    replace(run, content=run.content[max(0, start - offset) : end - offset])
                )
            if stop >= end:
                break
            index += 1
            offset = stop
        block = _build_block(element, parts, options.integer_font_size)
        block.start = start
        yield block, section_width


def _dewrap_width_for_height(
    paragraph: skia.textlayout.Paragraph,
    block: ParagraphBlock,
    base_width: float,
    available_height: float,
    font_collection: skia.textlayout.FontCollection,
    unicode: skia.Unicode,
) -> float:
    """Layout width for a block, widened only when it is too tall for its box.

    A block that fits the box height keeps ``base_width``, even where Skia broke a word.
    Otherwise a single-line box is widened to hold all of its text on one line, and a taller
    box is widened only enough to keep its widest word whole, so a paragraph that is simply
    too long overflows at the bottom. Leaves ``paragraph`` laid out at the returned width.
    """
    # The caller has already laid out the paragraph at base_width.
    pitch = block.pitch
    if available_height <= 0.0 or pitch <= 0.0:
        return base_width
    # With mixed runs, the first style cannot predict the height of later lines.
    if block.mixed_sizes and paragraph.Height <= available_height:
        return base_width
    line_height = (
        block.pitch if block.mixed_sizes else _probe_line_height(block, font_collection, unicode)
    )
    if line_height <= 0.0:
        return base_width

    # How many lines fit the remaining box height.
    target = max(1, int(available_height / pitch + _LINE_SLACK))
    if round(paragraph.Height / line_height) <= target:
        return base_width

    if target <= 1:
        # MaxIntrinsicWidth is the width with breaks only at explicit newlines.
        new_width = paragraph.MaxIntrinsicWidth + _WORD_SAFE_MARGIN
    else:
        new_width = max(
            base_width, _widest_word_width(block, font_collection, unicode) + _WORD_SAFE_MARGIN
        )
    if new_width != base_width:
        paragraph.layout(new_width)
    return new_width


def _build_block(
    element: Text, runs: list[ResolvedSpan], integer: bool, indices: tuple[int, ...] | None = None
) -> ParagraphBlock:
    """Preserve inline style changes within a single Skia paragraph."""
    style = skia.textlayout.ParagraphStyle()
    align = skia.textlayout.TextAlign
    style.setTextAlign(
        {
            "left": align.kLeft,
            "right": align.kRight,
            "center": align.kCenter,
            "justify": align.kJustify,
        }[element.align]
    )
    spans = []
    offset = 0
    previous = None
    for run in runs:
        text = run.content
        if indices is not None:
            # The labels decide the lines. A newline only breaks where its label changes,
            # because Crello's labels record the lines the browser drew, and the browser
            # sometimes kept text on one line across a stored newline.
            pieces = []
            for ch in text:
                label = indices[offset]
                if previous is not None and previous != label:
                    pieces.append("\n")
                if ch != "\n":
                    pieces.append(ch)
                previous = label
                offset += 1
            text = "".join(pieces)
        spans.append((text, run.style(element.line_spacing, integer)))
    largest = max(runs, key=lambda run: run.font_size)
    return ParagraphBlock(
        style,
        spans,
        largest.font_size * element.line_spacing,
        max(0.0, max(run.letter_spacing for run in runs)),
        list(runs[0].families),
        runs[0].glyph_size(integer),
        runs=tuple(runs),
        mixed_sizes=len(runs) > 1 and any(run.font_size != largest.font_size for run in runs),
    )


def make_font_collection(
    font_manager: skia.FontMgr | None = None,
) -> skia.textlayout.FontCollection:
    """A collection that resolves families through ``font_manager`` or the system fonts."""
    font_collection = skia.textlayout.FontCollection()
    font_collection.setDefaultFontManager(
        font_manager if font_manager is not None else skia.FontMgr()
    )
    return font_collection


def _build_paragraph(block, font_collection, unicode):
    builder = skia.textlayout.ParagraphBuilder(block.pstyle, font_collection, unicode)
    for text, ts in block.spans:
        builder.pushStyle(ts)
        builder.addText(text)
        builder.pop()
    return builder.Build()


def _indexed_block(
    element, runs, font_collection, unicode, wrap_tolerance, integer_font_size, policy
):
    """Prefer supplied breaks if they fit or automatic wrapping is too tall."""
    indices = element.line_indices
    if policy == "auto" or indices is None:
        return None
    if len(indices) != len(element.text) or any(type(i) is not int or i < 0 for i in indices):
        if policy == "strict":
            raise ValueError("line_indices must contain one nonnegative integer per character")
        return None
    block = _build_block(element, runs, integer_font_size, indices)
    if policy == "strict":
        return block
    width = element.width * (1 + wrap_tolerance) if element.width is not None else _NO_WRAP_WIDTH
    limit = (
        element.height + block.pitch * _LINE_SLACK if element.height is not None else float("inf")
    )
    paragraph = _build_paragraph(block, font_collection, unicode)
    paragraph.layout(_NO_WRAP_WIDTH)
    if paragraph.MaxIntrinsicWidth <= width and paragraph.Height <= limit:
        return block
    automatic = _build_block(element, runs, integer_font_size)
    paragraph = _build_paragraph(automatic, font_collection, unicode)
    paragraph.layout(width)
    return None if paragraph.Height <= limit else block


def layout_text(
    element: Text,
    runs: list[ResolvedSpan],
    font_collection: skia.textlayout.FontCollection,
    unicode: skia.Unicode,
    *,
    options: TextLayoutOptions = TextLayoutOptions(),
) -> Iterator[tuple[skia.textlayout.Paragraph, float, float, ParagraphBlock]]:
    """Yield each paragraph, its paint origin and its source block."""
    if not runs:
        return
    max_width = element.width
    block = _indexed_block(
        element,
        runs,
        font_collection,
        unicode,
        options.wrap_tolerance,
        options.integer_font_size,
        options.line_break_policy,
    )
    no_wrap = block is not None or options.wrap_mode == "none"
    if block is None:
        block = _build_block(element, runs, options.integer_font_size)
    paragraph = _build_paragraph(block, font_collection, unicode)
    if max_width is None or no_wrap:
        paragraph.layout(_NO_WRAP_WIDTH)
    if max_width is None:
        # Skia can round the available width down and rewrap a fractional line.
        max_width = max(1, ceil(paragraph.MaxIntrinsicWidth), ceil(paragraph.LongestLine))
        block.natural_width = max_width
    width = float(max_width)
    if element.align != "justify":
        width += width * options.wrap_tolerance
        if options.crello_spacing:
            width += block.letter_spacing

    oversized = []
    if no_wrap:
        width = max(width, float(paragraph.MaxIntrinsicWidth) + _WORD_SAFE_MARGIN)
        paragraph.layout(width)
    else:
        paragraph.layout(width)
        # Retry only if flooring the width excluded a line that fits at full precision.
        if options.crello_spacing and paragraph.Width < paragraph.MaxIntrinsicWidth <= width:
            width = ceil(width)
            paragraph.layout(width)
        if options.wrap_mode == "height" and element.height is not None:
            width = _dewrap_width_for_height(
                paragraph, block, width, float(element.height), font_collection, unicode
            )
        elif options.wrap_mode == "word" and paragraph.MaxIntrinsicWidth > width:
            # Skia can split a word even in a tall box. Only widen for an oversized word.
            oversized = [
                (a, b, w) for a, b, w in _word_widths(block, font_collection, unicode) if w > width
            ]

    block.explicit_lines = no_wrap
    if len(oversized) == 1 and oversized[0][:2] == (0, len(element.text)):
        width = oversized[0][2] + _WORD_SAFE_MARGIN
        paragraph.layout(width)
    elif oversized:
        # Only the oversized words get wider lines. Keep the original intrinsic
        # width for measurement, even when the surrounding text wraps.
        y = 0.0
        for section, section_width in _section_blocks(element, runs, options, oversized, width):
            section.intrinsic = paragraph.MaxIntrinsicWidth
            part = _build_paragraph(section, font_collection, unicode)
            part.layout(section_width)
            if y == 0 and options.trim_first_line:
                y -= _first_line_top_leading(section, part, font_collection, unicode)
            x = _origin(element, options, part, section, section_width, max_width)
            yield part, x, y, section
            y += part.Height
        return

    x = _origin(element, options, paragraph, block, width, max_width)
    y = (
        -_first_line_top_leading(block, paragraph, font_collection, unicode)
        if options.trim_first_line
        else 0.0
    )
    yield paragraph, x, y, block


def _origin(element, options, paragraph, block, width, max_width):
    # Chrome anchors an oversized word at the start of the box.
    align_width = max_width
    if options.wrap_mode == "word" and not block.explicit_lines:
        align_width = max(max_width, paragraph.LongestLine)
    # Skia centers in the actual paragraph width, including any extra tracking room.
    if options.crello_spacing and element.align == "center" and block.letter_spacing:
        width = paragraph.Width
    x = -(width - align_width) * _ALIGN_LEFT_FRACTION.get(element.align, 0.0)
    if options.crello_spacing:
        x += block.letter_spacing * _ALIGN_LS_CORRECTION.get(element.align, 0.0)
    elif element.align == "left" or (
        element.align in ("center", "right") and width == paragraph.LongestLine
    ):
        # Skia leaves half the tracking before the first glyph when flush left,
        # including an exact fit where it skips center/right alignment.
        x -= block.runs[0].letter_spacing / 2
    return x
