"""Analytic fixtures for typography, rotated boxes and alpha compositing."""

from dataclasses import replace

import numpy as np
import pytest
import skia
from conftest import title

from gd_renderer import Design, Ellipse, Image, Rectangle, Span
from gd_renderer.measure import measure_design, measure_text
from gd_renderer.rendering import Renderer, TextLayoutOptions


def test_hollow_image_and_shape():
    surface = skia.Surface(40, 40)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    canvas.drawCircle(
        20, 20, 16, skia.Paint(Color=skia.ColorBLACK, Style=skia.Paint.kStroke_Style, StrokeWidth=4)
    )
    ring = Image(image=surface.makeImageSnapshot())
    dot = Rectangle(x=17, y=17, width=6, height=6)
    d = measure_design(Design(40, 40, [ring, dot]))
    assert d.bbox_overlap[0].area == 36
    assert not d.ink_overlap
    assert d.elements[0].ink_occlusion.ratio == 0
    assert 0 < d.elements[0].ink_coverage < 0.5
    assert d.elements[1].ink_coverage == 1


def test_pair_masks_are_independent_of_occlusion():
    a = Rectangle(width=20, height=10)
    d = measure_design(Design(20, 10, [a, a, replace(a, opacity=0.5)]))
    assert [(p.first, p.second) for p in d.ink_overlap] == [(0, 1), (0, 2), (1, 2)]
    assert d.ink_overlap[1].area == pytest.approx(100, abs=0.5)
    assert d.ink_overlap[1].iomin == pytest.approx(1)
    assert d.elements[0].ink_occlusion.occluders == {1: 1.0}
    assert d.overlaps("shape", "shape") == d.ink_overlap
    with pytest.raises(ValueError):
        d.overlaps("unknown", "shape")
    with pytest.raises(ValueError):
        d.overlaps("shape", "shape", source="mask")


def glyph_alpha(renderer):
    # CoreText and FreeType antialias the same box glyph differently.
    design = Design(80, 60, [title(x=20, y=20, width=40)], background=None)
    return renderer.render(design).toarray()[:, :, 3].astype(float) / 255


@pytest.mark.parametrize("align", ["left", "center", "right"])
@pytest.mark.parametrize("crello", [False, True])
@pytest.mark.parametrize("width", [30, 30.5])
def test_fit(renderer, align, width, crello):
    if crello:
        renderer.text_layout = TextLayoutOptions.crello()
    t = title(align=align, width=width)
    report = measure_text(t, renderer=renderer)
    # Compare with independently painted pixels, including a fractional last column.
    design = Design(80, 60, [replace(t, x=20, y=20)], background=None)
    alpha = renderer.render(design).toarray()[:, :, 3].astype(float) / 255
    y, x = np.nonzero(alpha)
    assert report.ink_bbox.width == np.ptp(x) + 1
    assert report.ink_bbox.height == np.ptp(y) + 1
    inside = alpha[20:40, 20:50].sum() + (width - 30) * alpha[20:40, 50].sum()
    assert report.ink_coverage == pytest.approx(inside / (width * 20))
    assert report.ink_overflow == pytest.approx(1 - inside / alpha.sum())
    assert measure_design(design, renderer=renderer).elements[0].text == report


def test_wrapped_lines(renderer):
    t = title(content="abc def", width=39, height=39)
    m = measure_text(t, renderer=renderer)
    assert m.line_count == 2
    assert m.intrinsic_width == pytest.approx(70, abs=0.001)


def test_rotated_geometry(renderer):
    a = title(x=5, y=0, width=20, height=10, angle=90)
    b = replace(a, id="b")
    d = measure_design(Design(30, 20, [a, b, Ellipse(width=30, height=20)]), renderer=renderer)
    assert d.bbox_canvas_overflow.text.mean == pytest.approx(0.25)
    assert d.bbox_canvas_overflow.shapes.mean == 0 and d.bbox_canvas_overflow.images.mean is None
    assert d.bbox_overlap[0].iou == pytest.approx(1)
    assert d.bbox_overlap[0].iomin == pytest.approx(1)
    assert d.ink_overlap[0].iou == pytest.approx(1)
    assert d.ink_canvas_overflow.text.count == 2


def test_text_image_occlusion(renderer):
    surface = skia.Surface(40, 20)
    with surface as c:
        c.clear(skia.ColorTRANSPARENT)
        c.drawRect(skia.Rect.MakeWH(20, 20), skia.Paint(Color=skia.ColorBLACK))
    image = Image(width=40, height=20, image=surface.makeImageSnapshot())
    shape = Rectangle(width=40, height=20, opacity=0.5)
    d = measure_design(Design(40, 20, [title(width=40), image, shape]), renderer=renderer)
    text = d.elements[0]
    assert d.overlaps("image", "text") == d.overlaps("text", "image") == (d.ink_overlap[0],)
    assert d.overlaps("text", "shape", source="bbox") == (d.bbox_overlap[1],)
    assert d.summary()["text_ink_overlap_pairs"] == 0
    assert text.ink_occlusion.by_images == pytest.approx(0.5)
    assert text.ink_occlusion.by_shapes == pytest.approx(0.25, abs=0.003)
    assert text.ink_occlusion.ratio == pytest.approx(0.75, abs=0.003)
    assert sum(text.ink_occlusion.occluders.values()) == pytest.approx(text.ink_occlusion.ratio)
    assert d.elements[-1].ink_occlusion.ratio == 0


def test_hidden_and_outside():
    a = Rectangle(width=20, height=10, x=-10)
    cover = replace(a, x=0)
    d = measure_design(Design(20, 20, [a, cover, replace(a, x=-20), replace(a, opacity=0)]))
    assert d.elements[0].ink_canvas_overflow == 0.5
    assert d.elements[0].ink_occlusion.fully_occluded
    assert d.elements[2].ink_canvas_overflow == 1 and d.elements[2].ink_occlusion is None
    assert d.elements[3].ink_canvas_overflow is None
    assert [e.is_invisible for e in d.elements] == [True, False, True, True]


def test_ink_overlap(renderer):
    a = title(width=40)
    d = measure_design(Design(40, 20, [a, a]), renderer=renderer)
    assert d.ink_overlap[0].iou == pytest.approx(1)
    alpha = glyph_alpha(renderer)
    coverage = (alpha**2).sum() / alpha.sum()
    assert d.elements[0].ink_occlusion.by_text == pytest.approx(coverage)
    assert d.to_dict()["elements"][0]["ink_occlusion"]["fully_occluded"] == (coverage == 1)


def test_missing_and_empty():
    r = Renderer(missing_fonts="fallback")
    assert measure_text(title(font_family="Missing-xyz"), renderer=r).missing_fonts == (
        "Missing-xyz",
    )
    assert measure_text(title(content=""), renderer=r).ink_bbox is None
    with pytest.raises(ValueError, match="max_size"):
        measure_design(Design(1, 1, []), max_size=0)


def test_shape_margin():
    a = Rectangle(x=10, y=12, width=10, height=10)
    margins = measure_design(Design(50, 50, [a])).elements[0].bbox_margins
    assert (margins.left, margins.top, margins.right, margins.bottom) == (10, 12, 30, 28)


def test_text_coverage_by_image(renderer):
    surface = skia.Surface(1, 1)
    surface.getCanvas().clear(skia.ColorWHITE)
    image = Image(width=40, height=20, image=surface.makeImageSnapshot())
    d = measure_design(Design(40, 20, [image, title(width=40), image]), renderer=renderer)
    assert d.text_ink_occlusion.by_images == 1
    assert d.elements[0].ink_occlusion.fully_occluded
    assert d.elements[1].ink_occlusion.occluders == {2: 1.0}
    assert d.elements[2].ink_occlusion.visible_ratio == 1


def test_ink_overlap_matches_rendered_alpha(renderer):
    background = Rectangle(width=100, height=100)
    surface = skia.Surface(20, 30)
    with surface as canvas:
        canvas.clear(0x88123456)
        canvas.drawCircle(10, 15, 7, skia.Paint(Color=skia.ColorWHITE, AntiAlias=True))
    for element in (
        title(x=15.3, y=25.2, angle=23, opacity=0.6),
        Ellipse(width=39, height=23, x=30, y=30.5, angle=27, opacity=0.7),
        Image(width=30, height=40, x=20.5, y=25, image=surface.makeImageSnapshot(), angle=-15),
    ):
        expected = renderer.render(Design(100, 100, [element], background=None)).toarray()[:, :, 3]
        report = measure_design(Design(100, 100, [background, element]), renderer=renderer)
        assert report.elements[1].ink_canvas_overflow == 0
        assert report.ink_overlap[0].area == pytest.approx(expected.sum() / 255)


def test_opaque_background_overflows_all_edges():
    background = Rectangle(x=-5, y=-5, width=20, height=20)
    half = Rectangle(width=5, height=10)
    report = measure_design(Design(10, 10, [background, half, replace(half, x=5)]))
    element = report.elements[0]
    assert element.ink_canvas_overflow == 0.75
    assert element.ink_occlusion.occluders == {1: 0.5, 2: 0.5}
    assert element.is_invisible


@pytest.mark.parametrize("width,height", [(1600, 901), (901, 1600)])
def test_rounded_canvas_edge_preserves_real_overflow(width, height):
    surface = skia.Surface(2, 2)
    surface.getCanvas().clear(skia.ColorRED)
    box = Rectangle(width=width, height=height)
    image = Image(width=width, height=height, image=surface.makeImageSnapshot())
    report = measure_design(
        Design(width, height, [box, image, replace(box, x=10, y=10)]), max_size=1080
    )
    assert [e.ink_canvas_overflow for e in report.elements[:2]] == [0, 0]
    assert report.elements[2].ink_canvas_overflow > 0
    assert report.ink_canvas_overflow.shapes.rate == 0.5


@pytest.mark.parametrize("sizes", [(10, 40), (40, 10)])
def test_inline_size_changes_use_one_line(renderer, sizes):
    element = title(width=200, height=40, content=[Span("ab", font_size=s) for s in sizes])
    metrics = measure_text(element, renderer=renderer)
    assert metrics.line_count == 1
    assert metrics.intrinsic_width == pytest.approx(50)
    ink = renderer.render(Design(200, 100, [element], background=None)).toarray()[:, :, 3]
    assert ink[:, 40:].any()
    assert not ink[40:].any()


def test_design_ink_uses_the_design_raster_scale(renderer):
    text = title(x=50, y=50, width=100, height=40, content="ab")
    design = Design(2000, 1000, [text])
    # The design is sampled at 0.1, while the lone box fits max_size unscaled.
    ink = measure_design(design, renderer=renderer, max_size=200).elements[0].text.ink_bbox
    lone = measure_text(text, renderer=renderer, max_size=200).ink_bbox
    assert all(round(v * 0.1, 6).is_integer() for v in vars(ink).values())
    assert ink != lone


def test_crello_wraps_for_height_only_when_requested(renderer):
    t = title(content="ab cd ef", width=35)
    assert measure_text(t, renderer=renderer).line_count == 3
    renderer.text_layout = TextLayoutOptions.crello()
    assert measure_text(t, renderer=renderer).line_count == 1
    renderer.text_layout = TextLayoutOptions.crello(wrap_mode="word")
    assert measure_text(t, renderer=renderer).line_count == 3


@pytest.mark.parametrize("align", ["left", "center", "right"])
@pytest.mark.parametrize("spacing", [-4, 0, 4, 10])
@pytest.mark.parametrize("width", [40, 60, 76, 79, 80, 120])
def test_general_tracking(renderer, align, spacing, width):
    # Chrome, white-space: pre-wrap, GdTest at 20px. Each box glyph advances
    # 10px and has 1px side bearings. The final spacing affects alignment.
    t = title(align=align, width=width, letter_spacing=spacing)
    ink = measure_text(t, renderer=renderer).ink_bbox
    remaining = max(0, width - 4 * (10 + spacing))
    origin = remaining * {"left": 0, "center": 0.5, "right": 1}[align]
    assert ink.left == pytest.approx(origin + 1, abs=1)
    assert ink.right == pytest.approx(origin + 39 + 3 * spacing, abs=1)


def test_clipped_pairs_use_canvas_and_design_units():
    a = Rectangle(x=-10, width=20, height=10)
    d = measure_design(Design(100, 100, [a, a]), max_size=50)
    assert d.bbox_overlap[0].area == 200
    assert d.ink_overlap[0].area == 100
    assert d.ink_overlap[0].iou == 1
