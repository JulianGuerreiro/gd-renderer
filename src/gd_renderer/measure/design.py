"""Design-level benchmarking."""

from ..design import Design
from ..elements import Image, Text
from ..rendering import Renderer
from ..rendering.renderer import _get_scale_size, validate_max_size
from .geometry import area, clip, corners, extent, overlap
from .pixels import analyze_pixels
from .results import DesignMetrics, ElementMetrics, Sides
from .text import _measure_text


def measure_design(
    design: Design,
    *,
    renderer: Renderer | None = None,
    max_size: int | None = None,
) -> DesignMetrics:
    """Measure rotated boxes, text layout and rendered coverage.

    Parameters
    ----------
    design
        Canvas and elements in paint order.
    renderer
        Supplies registered fonts and layout options.
    max_size
        Limit the longest raster side in pixels.

    Returns
    -------
    DesignMetrics
        Element measurements, pairwise text overlaps and aggregate metrics.
    """
    report, _ = _measure_design(design, renderer or Renderer(), max_size)
    return report


def _measure_design(design, renderer, max_size, highlights=None, overlay=None):
    """Keep the resolved boxes for diagnostic overlays."""
    if not isinstance(design, Design):
        raise TypeError("measure_design expects Design")
    validate_max_size(max_size)
    w, h = design.width, design.height
    scale, _ = _get_scale_size(w, h, max_size)
    frame = [(0, 0), (w, 0), (w, h), (0, h)]
    element_metrics, pairs = [], []
    boxes = []
    layout_bounds = {}
    paragraphs = {}
    resolved_elements = []
    for i, element in enumerate(design.elements):
        metrics = None
        if isinstance(element, Text):
            metrics, paragraphs[i], element, layout_bounds[i] = _measure_text(
                element, renderer, max_size, scale, None if highlights is None else highlights[i]
            )
        elif isinstance(element, Image):
            element = element._sized()
        assert element.width is not None and element.height is not None
        resolved_elements.append(element)
        poly = corners(element)
        b = extent(poly)
        margins = Sides(b.left, b.top, w - b.right, h - b.bottom)
        contained = b.left >= 0 and b.top >= 0 and b.right <= w and b.bottom <= h
        inside = area(poly if contained else clip(poly, frame))
        overflow = max(0.0, 1 - inside / (element.width * element.height))
        if overflow < 1e-10:
            overflow = 0.0
        for j, (previous, box) in enumerate(boxes):
            if (
                box.right <= b.left
                or b.right <= box.left
                or box.bottom <= b.top
                or b.bottom <= box.top
            ):
                continue
            common = area(clip(previous, poly))
            if common > 1e-8:
                pairs.append(overlap(j, i, common, area(previous), area(poly)))
        boxes.append((poly, b))
        kind = "text" if metrics else "image" if isinstance(element, Image) else "shape"
        element_metrics.append(ElementMetrics(i, element.id, kind, overflow, margins, metrics))
    resolved = design.with_changes(elements=resolved_elements)
    ink_overlap = analyze_pixels(
        resolved, renderer, element_metrics, max_size, paragraphs, layout_bounds, overlay
    )
    return DesignMetrics(design.id, tuple(element_metrics), tuple(pairs), ink_overlap), resolved
