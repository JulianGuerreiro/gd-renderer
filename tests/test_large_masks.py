import pytest

from gd_renderer import Design, Ellipse, Rectangle
from gd_renderer.measure import measure_design, pixels


def test_off_canvas_mask():
    item = Rectangle(width=8100, height=8100, x=-100, y=-100)
    measured = measure_design(Design(1080, 1080, [item])).elements[0]
    assert measured.ink_canvas_overflow == pytest.approx(1 - (1080 / 8100) ** 2)
    assert measured.ink_coverage == 1


def test_tiled_alpha(monkeypatch):
    design = Design(
        75, 62, [Rectangle(width=124, height=99, x=-4, opacity=0.5), Ellipse(width=110, height=80)]
    )
    reference = measure_design(design)
    monkeypatch.setattr(pixels, "_TILE", 32)
    monkeypatch.setattr(pixels, "_SINGLE_SURFACE_PIXELS", 1024)
    tiled = measure_design(design)
    # Skia antialiasing along curved edges depends on the surface clip.
    assert tiled.ink_overlap[0].area == pytest.approx(reference.ink_overlap[0].area, abs=1)
    for a, b in zip(tiled.elements, reference.elements, strict=True):
        assert a.ink_canvas_overflow == pytest.approx(b.ink_canvas_overflow, abs=0.0002)
        assert a.ink_coverage == pytest.approx(b.ink_coverage, abs=0.0002)
    monkeypatch.setattr(pixels, "_MAX_MASK_PIXELS", 100)
    with pytest.raises(ValueError, match="mask too large"):
        measure_design(design)
