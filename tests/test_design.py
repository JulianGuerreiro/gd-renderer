import numpy as np
import pytest
from conftest import run_python

from gd_renderer import Design, Ellipse, Span, Text
from gd_renderer.rendering import Renderer


def test_invalid_color():
    with pytest.raises(ValueError, match="RRGGBB"):
        Text(content="Hello", width=40, height=20, color="bad")


@pytest.mark.parametrize("opacity", [-0.1, 1.1, float("nan")])
def test_invalid_opacity(opacity):
    with pytest.raises(ValueError, match="opacity"):
        Ellipse(width=20, height=20, opacity=opacity)


def test_design_freezes_element_and_span_order():
    labels = [0] * 5
    runs = [Span("first")]
    elements = [Text(content=runs, line_indices=labels)]
    design = Design(100, 20, elements)
    labels.clear()
    runs.clear()
    elements.clear()
    assert design.elements[0].text == "first"
    assert design.elements[0].line_indices == (0,) * 5
    with pytest.raises(TypeError, match="typed elements"):
        Design(100, 20, [{"type": "TextElement"}])


def test_renderer_rejects_dictionary():
    with pytest.raises(TypeError, match="Design"):
        Renderer().render({})


@pytest.mark.parametrize("width", [0, 1.5, True, float("inf")])
def test_invalid_dimensions(width):
    with pytest.raises(ValueError, match="dimensions"):
        Design(width, 10, [])


@pytest.mark.parametrize(
    "style", [{"font_size": -1}, {"weight": 0}, {"letter_spacing": float("nan")}]
)
def test_invalid_run_styles_fail_early(style):
    with pytest.raises(ValueError):
        Span("a", **style)
    with pytest.raises(ValueError):
        Text(width=10, height=10, content="a", **style)


@pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf")])
def test_invalid_wrap_tolerance(value):
    from gd_renderer.rendering import TextLayoutOptions

    with pytest.raises(ValueError, match="wrap_tolerance"):
        TextLayoutOptions(wrap_tolerance=value)


def test_immutable_design_edits():
    canvas = Design(100, 80, id="scene")
    sun = Ellipse(width=20, height=20)
    title = Text(width=100, height=20, content="Hello")
    original = canvas.add(sun, title)
    edited = original.with_changes(background=None).update_element(0, y=10, color="#FF775C")
    assert canvas.elements == ()
    assert original.elements == (sun, title)
    assert original.background == "#FFFFFF"
    assert sun.y == 0
    assert edited.id == "scene"
    assert edited.background is None
    assert edited.elements[0] == Ellipse(width=20, height=20, y=10, color="#FF775C")
    assert edited.elements[1] is title
    assert edited.remove(-1).elements == (edited.elements[0],)
    assert edited.update_element(-1, content="Bye").elements[1].text == "Bye"
    assert edited.elements[1].text == "Hello"
    assert original.remove(0).remove(0) == canvas


def test_design_edits_validate_changes():
    design = Design(100, 80).add(Ellipse(width=20, height=20))
    with pytest.raises(ValueError, match="dimensions"):
        design.with_changes(width=0)
    with pytest.raises(ValueError, match="opacity"):
        design.update_element(0, opacity=2)
    with pytest.raises(TypeError):
        design.update_element(0, content="Hello")
    with pytest.raises(TypeError, match="typed elements"):
        design.add({})
    for index in (-2, 1):
        with pytest.raises(IndexError):
            design.remove(index)
        with pytest.raises(IndexError):
            design.update_element(index, y=10)


def test_core_imports():
    run_python("""
import sys
import gd_renderer as api
from gd_renderer.rendering import Renderer
assert all(hasattr(api, name) for name in api.__all__)
Renderer().render(api.Design(4, 4, []))
assert not any(name.startswith("gd_renderer.datasets") for name in sys.modules)
""")


def test_invalid_field_names():
    with pytest.raises(ValueError, match="positive integers.*width=640.0"):
        Design(640.0, 480)
    design = Design(100, 80, [Text(content="abc")])
    invalid = {"italic": "no", "font_family": None, "opacity": True, "id": 42, "color": []}
    for field, value in invalid.items():
        with pytest.raises((ValueError, TypeError), match=field):
            design.update_element(0, **{field: value})
    with pytest.raises(TypeError):
        design.update_element(0, content=None)
    with pytest.raises(TypeError, match="italic"):
        Span("abc", italic=1)


def test_numpy_scalars_round_trip():
    text = Text(
        content=[Span("a"), Span("b", italic=np.bool_(True), weight=np.uint16(600))],
        x=np.float32(1.25),
        font_size=np.float64(22),
        line_indices=np.array([0, 1], dtype=np.int32),
    )
    design = Design(np.int64(100), np.uint32(80), [text])
    assert type(text.font_size) is float
    assert text.content[0].italic is None and text.content[1].italic is True
    assert Design.from_json(design.to_json()) == design
