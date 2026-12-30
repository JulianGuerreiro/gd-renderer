import pytest
from conftest import title

from gd_renderer import Design
from gd_renderer.measure import measure_design
from gd_renderer.rendering import MissingFontError, Renderer


def test_missing_glyphs(tmp_path, font_bytes):
    path = tmp_path / "limited.ttf"
    path.write_bytes(font_bytes)
    design = Design(120, 100, [title(content="a 夏🙂夏")])
    strict = Renderer(path, missing_fonts="error")
    for _ in range(2):
        with pytest.raises(MissingFontError, match="U\\+590F"):
            strict.render(design)
    strict.render(Design(120, 100, [title(content="ab\ncd")]))
    report = measure_design(design, renderer=Renderer(path, missing_fonts="fallback"))
    text = report.elements[0].text
    assert text.missing_glyphs == ("夏", "🙂")
    assert text.missing_fonts == ()
    assert report.summary()["missing_glyph_rate"] == 1


def test_worker_glyphs(tmp_path, font_bytes):
    from gd_renderer.measure import measure_dataset

    path = tmp_path / "limited.ttf"
    path.write_bytes(font_bytes)
    renderer = Renderer(path, missing_fonts="fallback")
    designs = [Design(120, 100, [title(content=c)]) for c in ("夏", "🙂")]
    results = measure_dataset(designs, renderer=renderer, workers=2, start_method="spawn")
    assert renderer.unresolved_glyphs == {"夏", "🙂"}
    assert results.summary()["missing_glyph_rate"] == 1


def test_registry_default_face(renderer):
    def design(family):
        return Design(120, 100, [title(content="Hello", width=100, font_family=family)])

    assert renderer.render(design("")).tobytes() == renderer.render(design("GdTest")).tobytes()
    with pytest.raises(MissingFontError, match="Missing font family"):
        renderer.render(design("Unknown"))
    renderer.missing_fonts = "fallback"
    report = measure_design(design("Unknown"), renderer=renderer)
    assert report.elements[0].text.missing_fonts == ("Unknown",)
    assert report.summary()["missing_glyph_rate"] == 0


def test_registered_default_family(tmp_path):
    from conftest import make_font

    from gd_renderer import Span, Text
    from gd_renderer.fonts import FontRegistry

    fonts = FontRegistry()
    renderer = Renderer(fonts, missing_fonts="error")
    for name, chars in [("AAA", "xyz"), ("Noto Sans", "Hello")]:
        path = tmp_path / f"{name}.ttf"
        path.write_bytes(make_font(name, chars="".join(sorted(set(chars)))))
        fonts.add_file(path)

    explicit = Design(120, 100, [Text(content="Hello", font_family="Noto Sans")])
    for content in ("Hello", [Span("Hello")]):
        design = Design(120, 100, [Text(content=content)])
        assert renderer.render(design).tobytes() == renderer.render(explicit).tobytes()
        assert measure_design(design, renderer=renderer).summary()["missing_glyph_rate"] == 0
