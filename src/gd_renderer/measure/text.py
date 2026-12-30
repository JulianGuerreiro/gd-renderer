"""Measure the same shaped paragraphs that Renderer paints."""

from ..elements import Text
from ..rendering import Renderer, layout
from ..rendering.renderer import validate_max_size
from .overflow import LAST_LINE_THRESHOLD, breaks, positions, source_offsets
from .pixels import text_mask
from .results import Sides, TextMetrics


def measure_text(
    text: Text, *, renderer: Renderer | None = None, max_size: int | None = None
) -> TextMetrics:
    """Measure in local coordinates before rotation, clipping and occlusion.

    Parameters
    ----------
    text
        Text element with a box and style.
    renderer
        Supplies registered fonts and layout options.
    max_size
        Limit the local ink raster resolution. Distances stay in design pixels.

    Returns
    -------
    TextMetrics
        Mask coverage, overflow, ink bounds, line count and font information.
    """
    if not isinstance(text, Text):
        raise TypeError("measure_text expects Text")
    validate_max_size(max_size)
    metrics, _, _, _ = _measure_text(text, renderer or Renderer(), max_size)
    return metrics


def _measure_text(text, renderer, max_size, scale=None, highlights=None):
    """Keep the shaped paragraphs for painting the transformed element mask.

    ``scale`` is the design's raster scale when the text is measured within a design.
    """
    paragraphs = []
    missing = set()
    glyphs = set()
    count = 0
    longest = intrinsic = 0.0
    box = Sides(0, 0, 0, 0)
    text, lines = renderer._prepare_text(text, text.id, missing, glyphs)
    sections = []
    source = text.text
    labels = []
    for p, x, y, block in lines:
        paragraphs.append((p, x, y))
        longest = max(0.0, p.LongestLine)
        intrinsic = max(intrinsic, block.intrinsic, p.MaxIntrinsicWidth)
        left = x + layout._ALIGN_LEFT_FRACTION.get(text.align, 0.0) * (p.Width - longest)
        if sections:
            box = Sides(min(box.left, left), box.top, max(box.right, left + longest), y + p.Height)
        else:
            box = Sides(left, y, left + longest, y + p.Height)
        part = "".join(run for run, _ in block.spans)
        if block.explicit_lines:
            source = part
        local = positions(p, part, block.explicit_lines)
        sections.append((block, part, local))
        if local is None:
            labels = None
        elif labels is not None:
            if block.intrinsic:
                labels.extend([count] * (block.start - len(labels)))
                labels.extend(count + label for label in local)
            else:
                labels = local
        explicit = 1 + part.count("\n")
        estimate = (
            explicit if block.explicit_lines else max(explicit, round(p.Height / block.pitch))
        )
        count += getattr(p, "LineCount", estimate)
    if labels is not None and len(labels) < len(source):
        labels.extend([count - 1] * (len(source) - len(labels)))
    ink_bbox, coverage, overflow, words, fraction = text_mask(
        text, renderer, box, max_size, paragraphs, sections, source, scale, highlights
    )
    offsets = source_offsets(text.text, source)
    starts = breaks(source, labels)
    metrics = TextMetrics(
        bbox_width=text.width,
        bbox_height=text.height,
        line_count=count,
        intrinsic_width=intrinsic,
        missing_fonts=tuple(sorted(missing)),
        missing_glyphs=tuple(sorted(glyphs)),
        ink_bbox=ink_bbox,
        ink_coverage=coverage,
        ink_overflow=overflow,
        line_breaks=None if starts is None else tuple(offsets[i] for i in starts),
        overflowing_words=None
        if words is None
        else tuple((offsets[a], offsets[b - 1] + 1) for a, b in words),
        horizontal_word_overflow=None if words is None else bool(words),
        last_line_ink_overflow=fraction,
        vertical_line_overflow=None if fraction is None else fraction > LAST_LINE_THRESHOLD,
    )
    return metrics, paragraphs, text, box
