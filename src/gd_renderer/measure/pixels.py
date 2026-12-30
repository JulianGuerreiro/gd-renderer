"""Cropped element masks and source-over visibility in canvas coordinates."""

from dataclasses import replace
from math import ceil, floor

import numpy as np
import skia

from ..elements import Text
from ..rendering.renderer import _get_scale_size
from .geometry import corners, extent, overlap
from .overflow import directional
from .results import Bounds, Occlusion

# Bound temporary N32 surfaces and their alpha planes for oversized elements.
_MAX_MASK_PIXELS = 256_000_000
_SINGLE_SURFACE_PIXELS = 64_000_000
_TILE = 2048


def _raster(renderer, element, index, bounds, sx, sy, paragraphs):
    # Include glyph overhang and antialiasing outside the nominal allocation.
    pad = 2
    if isinstance(element, Text):
        size = element.font_size
        if not isinstance(element.content, str):
            size = max([size] + [r.font_size or size for r in element.content])
        pad += ceil(2 * size * max(sx, sy))
    x, y = floor(bounds.left * sx) - pad, floor(bounds.top * sy) - pad
    w, h = ceil(bounds.right * sx) + pad - x, ceil(bounds.bottom * sy) + pad - y
    if w * h > _MAX_MASK_PIXELS:
        raise ValueError("Element mask too large. Reduce max_size.")
    if w * h <= _SINGLE_SURFACE_PIXELS:
        return x, y, _paint_mask(renderer, element, index, sx, sy, paragraphs, x, y, w, h)

    # Keep only one byte per pixel across tiles. The larger N32 drawing
    # surface and any compositing layers live for a single tile.
    mask = np.empty((h, w), dtype=np.uint8)
    for row in range(0, h, _TILE):
        for col in range(0, w, _TILE):
            tile = mask[row : row + _TILE, col : col + _TILE]
            # Keep clip boundaries away from the sampled edges.
            pad = 16
            painted = _paint_mask(
                renderer,
                element,
                index,
                sx,
                sy,
                paragraphs,
                x + col - pad,
                y + row - pad,
                tile.shape[1] + 2 * pad,
                tile.shape[0] + 2 * pad,
            )
            tile[:] = painted[pad:-pad, pad:-pad]
            del painted
    return x, y, mask


def _paint_mask(renderer, element, index, sx, sy, paragraphs, x, y, w, h):
    surface = skia.Surface(w, h)
    with surface as canvas:
        canvas.clear(skia.ColorTRANSPARENT)
        canvas.translate(-x, -y)
        canvas.scale(sx, sy)
        renderer._paint_elements(canvas, [(index, element)], paragraphs=paragraphs)
    # Direct A8 drawing can change image sampling and antialiased glyph coverage.
    # Draw exactly as Renderer does and transfer only the alpha plane to NumPy.
    mask = np.empty((h, w), dtype=np.uint8)
    if not surface.readPixels(skia.ImageInfo.MakeA8(w, h), mask, w):
        raise RuntimeError("Skia failed to extract the alpha channel")
    return mask


def text_mask(
    element, renderer, bounds, max_size, paragraphs, sections, source, scale=None, highlights=None
):
    """Ink bounds in local design pixels.

    ``scale`` is the raster scale as ``(sx, sy)``. Within a design it must be the design's
    scale, so the ink is sampled at the same resolution as the design's element masks. A lone
    text element defaults to fitting its own box within ``max_size``.
    """
    if not paragraphs or element.opacity == 0:
        return None, 0.0, None, None, None
    if scale is None:
        s = min(1.0, max_size / max(element.width, element.height)) if max_size else 1.0
        scale = (s, s)
    sx, sy = scale
    local = replace(element, x=0, y=0, angle=0)
    x, y, mask = _raster(renderer, local, 0, bounds, sx, sy, {0: paragraphs})
    rows, cols = np.flatnonzero(mask.max(axis=1)), np.flatnonzero(mask.max(axis=0))
    if not len(rows):
        return None, 0.0, None, None, None

    # Skip transparent padding when summing ink, but keep the original raster
    # origin for isolated words and lines. Moving it can change antialiasing.
    left, right = int(cols[0]), int(cols[-1]) + 1
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    total = float(mask[top:bottom, left:right].sum())
    ink = Bounds((x + left) / sx, (y + top) / sy, (x + right) / sx, (y + bottom) / sy)
    w, h = element.width * sx, element.height * sy
    fits_width = x + left >= 0 and x + right <= w
    fits_height = y + top >= 0 and y + bottom <= h
    if fits_width and fits_height:
        return ink, total / (255 * w * h), 0.0, [], 0.0

    def raster(parts):
        return _raster(renderer, local, 0, bounds, sx, sy, {0: parts})[2]

    # A partially covered column still touches the box for the whole-word test.
    columns = None
    if x + left < 0 or x + right > ceil(w):
        columns = (max(0, -x), max(0, ceil(w) - x))
    vertical = None if fits_height else (y, h)

    def capture(kind, alpha):
        if highlights is None or kind not in highlights:
            return
        # Retain just the painted region for the overlay, never the padded raster.
        rows = np.flatnonzero(alpha.max(axis=1))
        cols = np.flatnonzero(alpha.max(axis=0))
        region = alpha[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
        image = skia.Image.fromarray(
            region.reshape(*region.shape, 1).copy(), colorType=skia.kAlpha_8_ColorType
        )
        highlights[kind].append((image, x + int(cols[0]), y + int(rows[0])))

    capture("ink", mask)
    words, fraction = directional(
        element,
        renderer,
        sections,
        paragraphs,
        source,
        raster,
        mask,
        columns,
        vertical,
        capture if highlights is not None else None,
    )
    # Integrate only the part of each edge pixel inside the local allocation.
    crop = mask[max(0, -y) : max(0, ceil(h) - y), max(0, -x) : max(0, ceil(w) - x)]
    inside = float(crop.sum())
    dx = ceil(w) - w if x + mask.shape[1] >= ceil(w) else 0
    dy = ceil(h) - h if y + mask.shape[0] >= ceil(h) else 0
    if crop.size:
        if dx:
            inside -= dx * float(crop[:, -1].sum())
        if dy:
            inside -= dy * float(crop[-1].sum())
        inside += dx * dy * float(crop[-1, -1])
    return ink, inside / (255 * w * h), 1 - inside / total, words, fraction


def _visibility(elements, masks, sx, sy, overlay=None):
    pairs = []
    for i, (e, mask) in enumerate(zip(elements, masks, strict=True)):
        if mask is None:
            continue
        x, y, a, total = mask
        remaining = None
        parts = {}
        for j in range(i + 1, len(masks)):
            if masks[j] is None:
                continue
            u, v, b, other = masks[j]
            left, top = max(x, u), max(y, v)
            right, bottom = min(x + a.shape[1], u + b.shape[1]), min(y + a.shape[0], v + b.shape[0])
            if left >= right or top >= bottom:
                continue
            target = np.s_[top - y : bottom - y, left - x : right - x]
            covering = b[top - v : bottom - v, left - u : right - u]
            shared = np.minimum(a[target], covering)
            common = float(shared.sum(dtype=np.float64))
            if common and overlay is not None:
                overlay.intersection(i, j, left, top, shared)
            del shared
            if not common:
                continue
            pair = overlap(i, j, common, total, other)
            pairs.append(replace(pair, area=pair.area / (sx * sy)))
            if remaining is None:
                # Pairwise intersections always use the original mask.
                remaining = a.copy()
            loss = remaining[target] * covering
            removed = float(loss.sum(dtype=np.float64))
            if removed:
                parts[j] = removed / total
                remaining[target] -= loss
        if overlay is not None and parts:
            overlay.hidden(i, x, y, a, remaining, parts)
        visible = (
            float(remaining.sum(dtype=np.float64)) / total
            if parts and remaining is not None
            else 1.0
        )
        groups = [
            sum(r for j, r in parts.items() if elements[j].kind == k)
            for k in ("text", "image", "shape")
        ]
        occlusion = Occlusion(visible, parts, *groups)
        elements[i] = replace(e, ink_occlusion=occlusion, is_invisible=visible == 0)
        masks[i] = None
    return tuple(pairs)


def analyze_pixels(
    design, renderer, element_metrics, max_size, paragraphs, layout_bounds, overlay=None
):
    (sx, sy), (w, h) = _get_scale_size(design.width, design.height, max_size)
    masks = []
    for i, (element, metrics) in enumerate(zip(design.elements, element_metrics, strict=True)):
        bounds = extent(corners(element, layout_bounds.get(i)))
        x, y, mask = _raster(renderer, element, i, bounds, sx, sy, paragraphs)
        height, width = mask.shape
        left, top = max(0, x), max(0, y)
        right, bottom = min(w, x + width), min(h, y + height)
        box_alpha = 255 * element.width * sx * element.height * sy
        if left >= right or top >= bottom:
            masks.append(None)
            total = int(mask.sum())
            if overlay is not None and total:
                overlay.outside(i, x, y, mask)
            element_metrics[i] = replace(
                metrics,
                ink_coverage=metrics.text.ink_coverage
                if metrics.text
                else min(1.0, total / box_alpha),
                ink_canvas_overflow=1.0 if total else None,
                is_invisible=True,
            )
            continue
        x0, y0, x1, y1 = left - x, top - y, right - x, bottom - y
        crop = mask[y0:y1, x0:x1]
        # The renderer rounds the output dimensions but retains uniform scale.
        # Ignore the fractional last row/column only on a contained edge.
        # Text glyphs can extend beyond their allocation, so keep their ink.
        end_x = (
            x1
            if not metrics.text and sx * design.width > w and metrics.bbox_margins.right >= 0
            else width
        )
        end_y = (
            y1
            if not metrics.text and sy * design.height > h and metrics.bbox_margins.bottom >= 0
            else height
        )
        # Count each off-canvas pixel once, avoiding a second scan of the interior.
        outside = sum(
            int(strip.sum())
            for strip in (
                mask[:y0, :end_x],
                mask[y1:end_y, :end_x],
                mask[y0:y1, :x0],
                mask[y0:y1, x1:end_x],
            )
            if strip.size
        )
        if overlay is not None and outside:
            overlay.outside(i, x, y, mask[:end_y, :end_x])
        if metrics.text:
            rows = np.flatnonzero(crop.max(axis=1))
            cols = np.flatnonzero(crop.max(axis=0))
            if rows.size:
                crop = crop[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
                left += int(cols[0])
                top += int(rows[0])
        opaque = not metrics.text and crop.min() == 255
        inside = crop.size * 255 if opaque else int(crop.sum())
        total = inside + outside
        if inside:
            if opaque:
                # Materialize a writable array only if another element covers this one.
                alpha = np.broadcast_to(np.float32(1), crop.shape)
                mass = float(crop.size)
            else:
                alpha = np.divide(crop, np.float32(255), dtype=np.float32)
                mass = float(alpha.sum(dtype=np.float64))
            masks.append((left, top, alpha, mass))
        else:
            masks.append(None)
        element_metrics[i] = replace(
            metrics,
            ink_coverage=metrics.text.ink_coverage if metrics.text else min(1.0, total / box_alpha),
            ink_canvas_overflow=1 - inside / total if total else None,
            is_invisible=not inside,
        )
    return _visibility(element_metrics, masks, sx, sy, overlay)
