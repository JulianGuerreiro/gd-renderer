import numpy as np
import pytest
import skia

from gd_renderer import Design, Rectangle, Text
from gd_renderer.measure import visualize
from gd_renderer.rendering import Renderer, TextLayoutOptions


def test_directional_overlays_color_only_flagged_ink():
    renderer = Renderer(text_layout=TextLayoutOptions(wrap_mode="none"))
    design = Design(
        500,
        360,
        [
            Text(x=30, y=30, width=45, height=70, content="Sea mist", font_size=50),
            Text(x=30, y=170, width=200, height=55, content="Sea\nmist", font_size=50),
        ],
    )

    def pixels(check):
        return focused(design, "overflow", renderer=renderer, overflow=check)

    plain = focused(design, "overflow", renderer=renderer, elements=[])
    word, line, both = pixels("word"), pixels("line"), pixels("both")
    assert np.array_equal(focused(design, "overflow", renderer=renderer), pixels("ink"))
    assert np.array_equal(word[:150], both[:150])
    assert np.array_equal(line[150:], both[150:])
    assert np.array_equal(plain[:150], line[:150])
    assert np.array_equal(plain[150:], word[150:])
    assert np.any((word[:150, 110:, :3] == [255, 104, 104]).all(axis=2))
    assert np.any((line[230:] == [255, 104, 104]).all(axis=2))
    assert np.array_equal(plain[36:90, 36:69], both[36:90, 36:69])
    with pytest.raises(ValueError, match="overflow"):
        visualize(design, mode="overflow", overflow="typo")
    with pytest.raises(ValueError, match="overflow"):
        visualize(design, overflow="word")


def test_unavailable_line_check_is_labeled(monkeypatch):
    from gd_renderer.measure import text

    monkeypatch.setattr(text, "positions", lambda *args: None)
    design = Design(
        400, 200, [Text(x=15, y=60, width=250, height=20, content="Sea\nmist", font_size=50)]
    )
    assert visualize(design, mode="overflow", overflow="line").width() > design.width


def focused(design, mode, **kwargs):
    return visualize(design, mode=mode, labels=False, **kwargs).toarray(
        colorType=skia.kRGBA_8888_ColorType
    )[:, :, :3]


def test_intersections_use_ink_and_do_not_fill_holes():
    from gd_renderer import Ellipse

    d = Design(100, 100, [Rectangle(width=70, height=100), Ellipse(x=30, width=70, height=100)])
    overlap = focused(d, "overlap")
    hidden = focused(d, "occlusion")
    assert tuple(overlap[50, 50]) == (198, 162, 255)
    assert hidden[50, 50, 0] > hidden[50, 50, 2]
    assert np.array_equal(overlap[1, 32], hidden[1, 32])
    assert np.array_equal(overlap[50, 80], hidden[50, 80])
    with pytest.raises(ValueError, match="mode"):
        visualize(d, mode="typo")


def test_text_overlay_stops_at_box_and_bounds_mode_is_explicit():
    d = Design(300, 160, [Text(x=20, y=10, width=250, height=60, font_size=48, content="Hi\nHi")])
    overflow = focused(d, "overflow")
    red = (overflow == [255, 104, 104]).all(axis=2)
    assert not red[:70].any()
    assert red[70:].any()
    assert (focused(d, "bounds") == [90, 245, 225]).all(axis=2).any()


def test_selection_keeps_occluders_and_separates_annotations():
    d = Design(
        160, 90, [Rectangle(width=120, height=80), Rectangle(width=80, height=80, opacity=0.5)]
    )
    full = focused(d, "occlusion")
    assert np.array_equal(full, focused(d, "occlusion", elements=[0]))
    assert not np.array_equal(full, focused(d, "occlusion", elements=[1]))
    assert np.array_equal(focused(d, "overlap", elements=[1]), focused(d, "overlap", elements=[0]))
    assert visualize(d, mode="occlusion", elements=[0]).width() > 160
    assert visualize(d, mode="occlusion", elements=[1]).width() == 160
    for index in (-1, 2):
        with pytest.raises(ValueError, match="index"):
            visualize(d, mode="bounds", elements=[index])


def test_canvas_preserves_native_pixels_and_reveals_outside_ink():
    d = Design(
        100,
        70,
        [Rectangle(x=-10, y=30, width=40, height=50), Rectangle(x=110, width=10, height=10)],
    )
    pixels = focused(d, "canvas")
    assert pixels.shape == (80, 130, 3)
    assert tuple(pixels[50, 3]) == (255, 104, 104)
    assert tuple(pixels[4, 125]) == (255, 104, 104)
    assert focused(d, "canvas", elements=[0]).shape == (80, 110, 3)
    with pytest.raises(ValueError, match="too large"):
        focused(d.update_element(1, x=1e8), "canvas")


def test_overview_ignores_background_and_leaves_clean_design_unchanged():
    d = Design(
        300, 180, [Rectangle(width=300, height=180), Text(x=20, y=20, content="Hi", font_size=44)]
    )
    assert visualize(d).tobytes() == Renderer().render(d).tobytes()
    collision = d.add(d.elements[1])
    assert visualize(collision).width() > 300
    assert (focused(collision, "overview") == [198, 162, 255]).all(axis=2).any()
    assert visualize(collision, elements=[0]).width() == 300


def test_focused_line_highlight():
    d = Design(
        400, 200, [Text(x=15, y=15, width=250, height=70, content="Sea\nmist", font_size=50)]
    )
    line = focused(d, "overflow", overflow="line")
    assert (line[:85] == [198, 162, 255]).all(axis=2).any()
    assert (line[85:] == [255, 104, 104]).all(axis=2).any()


@pytest.mark.parametrize("letters", ["夏音", "عر"])
def test_annotation_fallback(letters):
    renderer = Renderer()

    def glyph(char):
        return renderer.render(Design(100, 80, [Text(content=char, weight=700)])).tobytes()

    if glyph(letters[0]) == glyph(letters[1]):
        pytest.skip("System fonts cannot distinguish these glyphs")

    def panel(char):
        # Only the label changes. Repetition makes its width exceed the detail line.
        element = Rectangle(id=char * 24, x=10, y=10, width=60, height=40)
        image = visualize(Design(100, 80, [element]), mode="bounds")
        return image.toarray()[:, 100:]

    first, second = map(panel, letters)
    assert not np.array_equal(first, second)
    for pixels in (first, second):
        assert np.all(pixels[:, -6:] == pixels[0, -1])
