"""Directional overflow measured from isolated ink in the original paragraph."""

import re
from dataclasses import replace
from math import ceil

import numpy as np
import skia

from ..rendering import layout

LAST_LINE_THRESHOLD = 0.2


def breaks(text, labels):
    """Offsets of visible characters beginning new lines, ignoring whitespace ownership."""
    if labels is None or len(labels) != len(text):
        return None
    previous = None
    starts = []
    for i, (char, label) in enumerate(zip(text, labels, strict=True)):
        if char.isspace():
            continue
        if previous is not None and previous != label:
            starts.append(i)
        previous = label
    return starts


def source_offsets(original, rendered):
    """Line annotations can replace newlines. Only non-whitespace offsets are queried."""
    if original == rendered:
        return range(len(original))
    indices = iter(i for i, char in enumerate(original) if char != "\n")
    return [next(indices) if char != "\n" else -1 for char in rendered]


def positions(paragraph, text, explicit=False):
    """Map Python characters to physical lines using Skia’s UTF-8 byte offsets."""
    if not hasattr(paragraph, "getLineNumberAt"):
        if not explicit and paragraph.MaxIntrinsicWidth > paragraph.Width:
            return None
        line = 0
        labels = []
        for char in text:
            labels.append(line)
            line += char == "\n"
        return labels
    if paragraph.LineCount == 1:
        return [0] * len(text)
    offset = 0
    result = []
    for char in text:
        result.append(paragraph.getLineNumberAt(offset))
        offset += len(char.encode("utf8"))
    if -1 in result:
        return None
    return result


def _isolated_spans(block, transparent, start, end):
    # Keep all characters for shaping, kerning, alignment and wrapping.
    spans = []
    offset = 0
    for (run, style), hidden in zip(block.spans, transparent, strict=True):
        a = min(len(run), max(0, start - offset))
        b = min(len(run), max(0, end - offset))
        for part, paint in ((run[:a], hidden), (run[a:b], style), (run[b:], hidden)):
            if part:
                spans.append((part, paint))
        offset += len(run)
    return spans


def _grouped(words, group, mask, columns):
    # Each pixel inherits its word's index, one bit per pair of complementary masks.
    owners = np.zeros(mask.shape, dtype=np.int32)
    for bit in range((len(words) - 1).bit_length()):
        flag = 1 << bit

        yes, no = group(flag, flag), group(flag, 0)
        # Overlapping words or changed shaping require individual checks.
        if (
            yes is None
            or no is None
            or np.logical_and(yes, no).any()
            or not np.array_equal(yes | no, mask)
        ):
            return None
        owners[yes != 0] |= flag

    if owners.max() >= len(words):
        return None
    lo, hi = columns
    visible = np.bincount(owners[mask != 0], minlength=len(words))
    inside = np.bincount(owners[:, lo:hi][mask[:, lo:hi] != 0], minlength=len(words))
    outside = (visible > 0) & (inside == 0)
    return [words[i] for i in np.flatnonzero(outside)]


def whole_word_outside(mask, lo, hi):
    """Ignore invisible words and include every column touching the box."""
    return bool(mask.any() and not mask[:, lo:hi].any())


def outside_vertical(mask, top, height):
    """Fraction of alpha above or below the box, including fractional edge pixels."""
    rows = mask.sum(axis=1)
    total = float(rows.sum())
    if not total:
        return 0.0
    end = ceil(height) - top
    inside = float(rows[max(0, -top) : max(0, end)].sum())
    if 0 < end <= len(rows):
        inside -= float(rows[end - 1]) * (ceil(height) - height)
    return (total - inside) / total


def directional(
    element, renderer, sections, paragraphs, source, raster, mask, columns, vertical, capture=None
):
    """Return outside word spans and last-line fraction, or None when uncertain."""
    block, part, labels = sections[-1]
    paragraph = paragraphs[-1][0]
    exact = hasattr(paragraph, "getLineNumberAt")
    transparent = {}

    def hidden_styles(index):
        if index not in transparent:
            hidden = []
            for run in sections[index][0].runs:
                style = run.style(element.line_spacing, renderer.text_layout.integer_font_size)
                style.setColor(skia.ColorTRANSPARENT)
                hidden.append(style)
            transparent[index] = hidden
        return transparent[index]

    def isolate(index, spans):
        original, text, lines = sections[index]
        p = paragraphs[index][0]
        q = layout._build_paragraph(
            replace(original, spans=spans), renderer._font_collection, renderer._unicode
        )
        q.layout(p.Width)
        if (
            q.Height != p.Height
            or abs(q.LongestLine - p.LongestLine) > 0.01
            or (exact and (lines is None or positions(q, text) != lines))
        ):
            return None
        return q

    def selected(a, b):
        if a == 0 and b == len(source):
            return mask
        parts = []
        for index, (section, text, _) in enumerate(sections):
            start, end = a - section.start, b - section.start
            if end <= 0:
                break
            if start >= len(text):
                continue
            q, x, y = paragraphs[index]
            if start > 0 or end < len(text):
                q = isolate(index, _isolated_spans(section, hidden_styles(index), start, end))
                if q is None:
                    return None
            parts.append((q, x, y))
        return raster(parts)

    ranges = [m.span() for m in re.finditer(r"\S+", source)] if columns is not None else []

    def group(flag, on):
        if len(sections) > 1:
            return raster([p for i, p in enumerate(paragraphs) if i & flag == on])
        style, hidden = block.spans[0][1], hidden_styles(0)[0]
        spans = []
        end = 0
        for i, (a, b) in enumerate(ranges):
            if (i & flag) == on:
                if end < a:
                    spans.append((source[end:a], hidden))
                spans.append((source[a:b], style))
                end = b
        if end < len(source):
            spans.append((source[end:], hidden))
        q = isolate(0, spans)
        _, x, y = paragraphs[0]
        return None if q is None else raster([(q, x, y)])

    def can_group():
        if len(sections) == 1:
            return len(block.spans) == 1
        # Paint entire sections only if each corresponds to exactly one word.
        return [(b.start, b.start + len(t)) for b, t, _ in sections] == ranges

    def outside_words():
        # Amortize the paired paints and bound the temporary pixel IDs to 16 MB.
        # Highlight overlays need separate crops for interpolation after rotation.
        if capture is None and len(ranges) >= 64 and can_group() and mask.size <= 4_000_000:
            grouped = _grouped(ranges, group, mask, columns)
            if grouped is not None:
                return grouped

        words = []
        for span in ranges:
            word = selected(*span)
            if word is None:
                return None
            if whole_word_outside(word, *columns):
                words.append(span)
                if capture is not None:
                    capture("word", word)
        return words

    words = [] if columns is None else outside_words()
    if vertical is None:
        return words, 0.0
    if labels is None:
        return words, None
    last = paragraph.LineCount - 1 if exact else part.count("\n")
    if (last <= 0 and len(sections) == 1) or last not in labels:
        return words, 0.0
    start = block.start + labels.index(last)
    line = selected(start, len(source))
    if line is None:
        return words, None
    fraction = outside_vertical(line, *vertical)
    if capture is not None and fraction > LAST_LINE_THRESHOLD:
        capture("line", line)
    return words, fraction
