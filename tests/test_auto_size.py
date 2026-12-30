"""Automatic boxes must agree across drawing, measurement and serialization."""

import pytest
import skia

from gd_renderer import Design, Ellipse, Image, Rectangle, Span, Text
from gd_renderer.measure import measure_design, measure_text, visualize
from gd_renderer.rendering import Renderer, TextLayoutOptions


@pytest.mark.parametrize("align", ["left", "center", "right", "justify"])
@pytest.mark.parametrize("options", [TextLayoutOptions(), TextLayoutOptions.crello()])
def test_resolve_matches_automatic_layout(align, options):
    renderer = Renderer(text_layout=options)
    text = Text(
        content=[Span("Live music starts at "), Span("8 pm\nFriday", weight=700)],
        font_size=13.4,
        letter_spacing=1.3,
        line_spacing=1.25,
        x=25,
        y=20,
        align=align,
        angle=12,
    )
    original = Design(320, 120, [text])
    fixed = renderer.resolve(original)
    element = fixed.elements[0]
    metrics = measure_text(text, renderer=renderer)
    assert metrics.line_count == 2
    assert metrics.bbox_width == element.width
    assert metrics.bbox_height == element.height
    assert metrics.intrinsic_width <= element.width <= metrics.intrinsic_width + 1.01
    assert text.width is text.height is None
    assert fixed == renderer.resolve(fixed)
    assert renderer.render(original).tobytes() == renderer.render(fixed).tobytes()
    assert measure_design(original, renderer=renderer) == measure_design(fixed, renderer=renderer)
    assert (
        visualize(original, renderer=renderer).tobytes()
        == visualize(fixed, renderer=renderer).tobytes()
    )


def test_text_dimensions_are_independent(fonts):
    renderer = Renderer(fonts=fonts)
    text = Text(content="ABC\nDE", font_family="Test Sans", font_size=20)
    design = Design(100, 120, [text])
    resolved = renderer.resolve(design).elements[0]
    assert (resolved.width, resolved.height) == (30, 40)
    short = renderer.resolve(design.update_element(0, height=10)).elements[0]
    assert (short.width, short.height) == (30, 10)
    assert measure_text(short, renderer=renderer).ink_overflow > 0
    narrow = design.update_element(0, content="ABC DEF", width=32)
    wrapped = renderer.resolve(narrow).elements[0]
    assert (wrapped.width, wrapped.height) == (32, 40)
    assert renderer.resolve(narrow.update_element(0, width=None)).elements[0].height == 20


@pytest.mark.parametrize("content", ["", [], "\n", "   "])
def test_empty_auto_text(content):
    design = Design(100, 80, [Text(content=content)])
    fixed = Renderer().resolve(design)
    assert fixed.elements[0].width > 0
    assert fixed.elements[0].height > 0
    assert measure_design(design).elements[0].is_invisible
    assert Design.from_json(fixed.to_json()) == fixed


@pytest.mark.parametrize(
    "sizes, expected",
    [
        ({}, (12, 8)),
        ({"width": 6}, (6, 4)),
        ({"height": 3}, (4.5, 3)),
        ({"width": 6, "height": 6}, (6, 6)),
    ],
)
def test_image_sizing_and_json(sizes, expected):
    surface = skia.Surface(12, 8)
    surface.getCanvas().clear(skia.ColorBLUE)
    image = Image(image=surface.makeImageSnapshot(), x=10, y=12, angle=30, **sizes)
    design = Design(80, 80, [image, Text(content="Hi")])
    data = design.to_dict()
    for key in ("width", "height"):
        assert (key in data["elements"][0]) == (key in sizes)
        assert key not in data["elements"][1]
    renderer = Renderer()
    restored = Design.from_json(design.to_json())
    fixed = renderer.resolve(restored)
    resized = renderer.resolve(restored.update_element(0, width=30)).elements[0]
    assert resized.height == sizes.get("height", 20)
    assert (fixed.elements[0].width, fixed.elements[0].height) == expected
    assert renderer.render(design).tobytes() == renderer.render(fixed).tobytes()
    assert measure_design(design) == measure_design(fixed)


def test_shapes_still_require_dimensions():
    with pytest.raises(TypeError):
        Rectangle(width=10)
    with pytest.raises(ValueError):
        Ellipse(width=None, height=10)
    with pytest.raises(ValueError):
        Text(content="A", width=0)
