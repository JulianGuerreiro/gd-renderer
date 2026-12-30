"""Diagnostic overlays in output pixel coordinates."""

from collections.abc import Iterable
from typing import Literal

import numpy as np
import skia

from ..design import Design
from ..elements import Text
from ..rendering import Renderer
from ..rendering.layout import make_font_collection
from ..rendering.renderer import _get_scale_size
from .design import _measure_design
from .geometry import corners


def visualize(
    design: Design,
    *,
    renderer: Renderer | None = None,
    max_size: int | None = None,
    mode: Literal["overview", "overflow", "overlap", "occlusion", "bounds", "canvas"] = "overview",
    overflow: Literal["ink", "word", "line", "both"] = "ink",
    elements: Iterable[int] | None = None,
    labels: bool = True,
) -> skia.Image:
    """Inspect measured ink and placement on a rendered design.

    Parameters
    ----------
    design
        Canvas and elements in paint order.
    renderer
        Use the same renderer as the measurement run.
    max_size
        Limit the longest side before adding margins and labels.
    mode
        The default overview shows overflow, text collisions and hidden text.
        Choose "overflow", "overlap", "occlusion", "canvas" or "bounds" to focus.
    overflow
        In overflow mode choose "ink" (default), "word", "line" or "both".
    elements
        Zero-based element indices to inspect. Other elements still participate.
    labels
        Add names and measurements beside the image.

    Returns
    -------
    skia.Image
        Includes space for annotations and any off-canvas ink shown in overview or canvas mode.

    Raises
    ------
    ValueError
        For unknown modes, incompatible options, invalid indices or oversized output.
    """
    renderer = renderer or Renderer()
    if mode not in ("overview", "overflow", "overlap", "occlusion", "bounds", "canvas"):
        raise ValueError("Unknown visualization mode")
    if overflow not in ("ink", "word", "line", "both"):
        raise ValueError("Unknown overflow check")
    if mode != "overflow" and overflow != "ink":
        raise ValueError("Directional checks require mode='overflow'")
    indices = range(len(design.elements))
    selected = set(indices if elements is None else elements)
    if any(type(i) is not int or i not in indices for i in selected):
        raise ValueError("Invalid element index")
    return _inspect(design, renderer, max_size, mode, overflow, labels, selected)


def _outline(canvas, points, color, dashed=False):
    path = skia.Path()
    path.addPoly(points, True)
    for width, tint in ((4, 0x88102036), (2, color)):
        paint = skia.Paint(
            Color=tint, AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width
        )
        if dashed:
            paint.setPathEffect(skia.DashPathEffect.Make([12, 8], 0))
        canvas.drawPath(path, paint)


_CORAL = 0xFFFF6868
_VIOLET = 0xFFC6A2FF
_AMBER = 0xFFFFCA58


class _Overlay:
    """Combine mask intersections as they are measured, without storing every pair."""

    def __init__(self, mode, w, h, selected, elements):
        self.text = {i for i, element in enumerate(elements) if isinstance(element, Text)}
        self.mode = mode
        self.w, self.h = w, h
        self.planes = {}
        self.selected = selected
        self.spill = []
        self.spill_points = {}
        self.left = self.top = 0
        self.right, self.bottom = w, h
        self.anchors = {}

    def outside(self, i, x, y, mask):
        if self.mode not in ("canvas", "overview") or i not in self.selected:
            return
        rows = np.flatnonzero(mask.max(axis=1))
        cols = np.flatnonzero(mask.max(axis=0))
        x0, y0 = int(cols[0]), int(rows[0])
        x1, y1 = int(cols[-1]) + 1, int(rows[-1]) + 1
        self.left, self.top = min(self.left, x + x0), min(self.top, y + y0)
        self.right, self.bottom = max(self.right, x + x1), max(self.bottom, y + y1)
        image = skia.Image.fromarray(
            mask[y0:y1, x0:x1].reshape(y1 - y0, x1 - x0, 1).copy(),
            colorType=skia.kAlpha_8_ColorType,
        )
        self.spill.append((image, x + x0, y + y0))
        # Choose a painted point on the edge with the largest overhang.
        _, edge = max(
            (x + x1 - self.w, "right"),
            (-x - x0, "left"),
            (-y - y0, "top"),
            (y + y1 - self.h, "bottom"),
        )
        if edge in ("left", "right"):
            col = x0 if edge == "left" else x1 - 1
            row = int(mask[:, col].argmax())
        else:
            row = y0 if edge == "top" else y1 - 1
            col = int(mask[row].argmax())
        self.spill_points[i] = (x + col, y + row)

    def draw_spill(self, canvas):
        rect = skia.Rect.MakeWH(self.w, self.h)
        with skia.AutoCanvasRestore(canvas):
            canvas.clipRect(rect, skia.ClipOp.kDifference)
            for image, x, y in self.spill:
                canvas.drawImage(image, x, y, skia.SamplingOptions(), skia.Paint(Color=_CORAL))
        canvas.drawRect(
            rect, skia.Paint(Color=skia.ColorWHITE, Style=skia.Paint.kStroke_Style, StrokeWidth=2)
        )

    def add(self, color, x, y, alpha):
        if color not in self.planes:
            self.planes[color] = np.zeros((self.h, self.w), dtype=np.uint8)
        target = self.planes[color][y : y + alpha.shape[0], x : x + alpha.shape[1]]
        np.maximum(target, np.rint(alpha * 255).astype(np.uint8), out=target)

    def intersection(self, i, j, x, y, shared):
        text_pair = self.mode == "overview" and i in self.text and j in self.text
        if (self.mode == "overlap" or text_pair) and (i in self.selected or j in self.selected):
            self.anchors[i, j] = _anchor(x, y, shared)
            self.add(_VIOLET, x, y, shared)

    def hidden(self, i, x, y, original, remaining, parts):
        # The overview already shows text pairs. Skip decorative backgrounds.
        covered = self.mode == "overview" and i in self.text and not self.text.issuperset(parts)
        if (self.mode == "occlusion" or covered) and i in self.selected:
            loss = original - remaining
            self.anchors[i] = _anchor(x, y, loss)
            self.add(_AMBER, x, y, loss)

    def draw(self, canvas):
        for color in (_AMBER, _VIOLET):
            if color not in self.planes:
                continue
            plane = self.planes[color]
            mask = skia.Image.fromarray(
                plane.reshape(self.h, self.w, 1), colorType=skia.kAlpha_8_ColorType
            )
            paint = skia.Paint(Color=color)
            if color == _AMBER:
                paint.setShader(
                    skia.GradientShader.MakeLinear(
                        [(0, 0), (6, 6)],
                        [_AMBER, _AMBER, 0xFFAB6611, 0xFFAB6611],
                        [0, 0.72, 0.72, 1],
                        skia.TileMode.kRepeat,
                    )
                )
            canvas.drawImage(mask, 0, 0, skia.SamplingOptions(), paint)


def _anchor(x, y, mask):
    col = int(np.flatnonzero(mask.max(axis=0))[-1])
    return x + col, y + int(mask[:, col].argmax())


def _surface(w, h):
    if w * h > 64_000_000 or max(w, h) > 65535:
        raise ValueError("Inspection image too large. Reduce max_size or select fewer elements.")
    return skia.Surface(w, h)


def _percent(value):
    return "<0.1%" if 0 < value < 0.0005 else f"{value:.1%}"


def _inspect(design, renderer, max_size, mode, overflow, labels, selected):
    (sx, sy), (w, h) = _get_scale_size(design.width, design.height, max_size)
    overlay = _Overlay(mode, w, h, selected, design.elements)
    kinds = ()
    if mode in ("overflow", "overview"):
        kinds = ("line", "word") if overflow == "both" else (overflow,)
    regions = [
        {kind: [] for kind in kinds} if i in selected else {} for i in range(len(design.elements))
    ]
    report, design = _measure_design(design, renderer, max_size, regions, overlay)
    if (
        mode == "overview"
        and not overlay.spill
        and not overlay.planes
        and not any(e.index in selected and e.text and e.text.ink_overflow for e in report.elements)
    ):
        return renderer.render(design, max_size=max_size)
    surface = _surface(overlay.right - overlay.left, overlay.bottom - overlay.top)
    canvas = surface.getCanvas()
    canvas.clear(0xFF273A51)
    canvas.translate(-overlay.left, -overlay.top)
    canvas.drawImage(renderer.render(design, max_size=max_size), 0, 0)
    if mode != "bounds":
        canvas.drawColor(0x9E102036)
    if mode == "canvas" or overlay.spill:
        overlay.draw_spill(canvas)
    notes = []

    def name(i):
        element = design.elements[i]
        title = (
            " ".join(getattr(element, "text", "").split()) or element.id or type(element).__name__
        )
        return f"#{i}  " + (title[:24] + "…" if len(title) > 25 else title)

    for pair in report.ink_overlap:
        key = pair.first, pair.second
        if key in overlay.anchors:
            notes.append(
                (
                    overlay.anchors[key],
                    _VIOLET,
                    name(pair.first),
                    f"Overlaps {name(pair.second)} · {pair.area:.2f} px²",
                )
            )
    for element, metrics in zip(design.elements, report.elements, strict=True):
        i = metrics.index
        if i not in selected:
            continue
        assert element.width is not None and element.height is not None
        box = [(x * sx, y * sy) for x, y in corners(element)]
        text = metrics.text
        anchor = max(box)
        if i in overlay.spill_points:
            notes.append(
                (
                    overlay.spill_points[i],
                    _CORAL,
                    name(i),
                    f"{_percent(metrics.ink_canvas_overflow)} outside canvas",
                )
            )
        if i in overlay.anchors and metrics.ink_occlusion:
            hidden = metrics.ink_occlusion
            owners = sorted(hidden.occluders, key=hidden.occluders.__getitem__, reverse=True)
            by = name(owners[0]) + (f" + {len(owners) - 1} more" if len(owners) > 1 else "")
            notes.append(
                (overlay.anchors[i], _AMBER, name(i), f"{_percent(hidden.ratio)} hidden by {by}")
            )
        if mode == "bounds":
            notes.append(
                (anchor, 0xFF5AF5E1, name(i), f"{element.width:g} × {element.height:g} px")
            )
            _outline(canvas, box, 0xFF5AF5E1)
            if text and text.ink_bbox:
                _outline(
                    canvas,
                    [(x * sx, y * sy) for x, y in corners(element, text.ink_bbox)],
                    0xFFFFD26B,
                )
        if not text:
            continue
        checks = {
            "ink": text.ink_overflow,
            "word": text.horizontal_word_overflow,
            "line": text.vertical_line_overflow,
        }
        for kind in kinds:
            if checks[kind] is None and text.ink_bbox:
                notes.append(
                    (anchor, skia.ColorWHITE, name(i), f"{kind.capitalize()} check unavailable")
                )
            if not checks[kind]:
                continue
            if kind == "word":
                detail = "Whole word outside horizontally"
            elif kind == "line":
                detail = f"{_percent(text.last_line_ink_overflow)} of last line outside"
            else:
                detail = f"{_percent(text.ink_overflow)} outside text box"
            notes.append((anchor, _CORAL, name(i), detail))
            _outline(canvas, box, skia.ColorWHITE, dashed=True)
            with skia.AutoCanvasRestore(canvas):
                canvas.scale(sx, sy)
                canvas.translate(element.x, element.y)
                canvas.rotate(element.angle, element.width / 2, element.height / 2)
                canvas.scale(1 / sx, 1 / sy)
                rect = skia.Rect.MakeWH(element.width * sx, element.height * sy)
                if kind == "line":
                    rect = skia.Rect.MakeLTRB(-1e9, 0, 1e9, element.height * sy)
                for color in [_VIOLET, _CORAL] if kind == "line" else [_CORAL]:
                    if color == _CORAL and kind != "word":
                        canvas.clipRect(rect, skia.ClipOp.kDifference, True)
                    for image, x, y in regions[metrics.index][kind]:
                        canvas.drawImage(
                            image,
                            x,
                            y,
                            skia.SamplingOptions(skia.FilterMode.kLinear),
                            skia.Paint(Color=color),
                        )
    overlay.draw(canvas)
    image = surface.makeImageSnapshot()
    return _annotate(image, notes, overlay) if labels and notes else image


def _annotate(image, notes, overlay):
    w, h = image.width(), image.height()
    size = min(32, max(15, max(w, h) / 46))
    fonts = make_font_collection()
    unicode = skia.Unicode.ICU_Make()

    def line(text, color, font_size, weight):
        style = skia.textlayout.TextStyle()
        style.setFontSize(font_size)
        style.setFontStyle(weight)
        style.setColor(color)
        builder = skia.textlayout.ParagraphBuilder(skia.textlayout.ParagraphStyle(), fonts, unicode)
        builder.pushStyle(style)
        builder.addText(text)
        paragraph = builder.Build()
        paragraph.layout(1e6)
        return paragraph

    rows = [
        (
            anchor,
            color,
            line(title, skia.ColorWHITE, size, skia.FontStyle.Bold()),
            line(detail, color, size * 0.86, skia.FontStyle.Normal()),
        )
        for anchor, color, title, detail in sorted(notes, key=lambda n: n[0][1])
    ]
    width = max(max(t.LongestLine, d.LongestLine) for _, _, t, d in rows)
    step = int(max(3.4 * size, max(t.Height + d.Height for _, _, t, d in rows) + size * 0.6))
    height = max(h, len(notes) * step)
    surface = _surface(w + int(width + 3 * size), height)
    canvas = surface.getCanvas()
    canvas.clear(0xFF0C192B)
    canvas.drawImage(image, 0, 0)
    previous = -step // 2
    for k, ((x, y), color, t, d) in enumerate(rows):
        x, y = x - overlay.left, y - overlay.top
        center = min(max(y, previous + step), height - (len(notes) - k - 0.5) * step)
        previous = center
        paint = skia.Paint(Color=color, AntiAlias=True, StrokeWidth=1.5)
        x, y = min(max(0, x + 5), w), min(max(y, 0), h)
        canvas.drawLine(x, y, w + size, center, paint)
        canvas.drawCircle(x, y, 3, paint)
        left = w + size * 1.6
        top = center - (t.Height + d.Height + size * 0.15) / 2
        t.paint(canvas, left, top)
        d.paint(canvas, left, top + t.Height + size * 0.15)
    return surface.makeImageSnapshot()
