import pytest

from gd_renderer import Design, Span, Text
from gd_renderer.fonts import FontRegistry, FontStyle
from gd_renderer.rendering import MissingFontError, Renderer


def test_register_and_share(fonts):
    registry = FontRegistry()
    first = Renderer(fonts=registry)
    registry.add_file(fonts / "TestSans.ttf")
    assert registry.has("TEST_sans")
    assert not registry.has("Absent")
    assert registry.styles("Absent") == ()
    assert registry.styles("Test Sans") == (FontStyle(400, False, 5),)
    registry.add_directory(fonts)
    assert registry.families() == ("Test Sans",)
    assert [style.weight for style in registry.styles("Test Sans")] == [400, 700]
    second = Renderer(fonts=registry)
    design = _sample("Test Sans", weight=700)
    pixels = first.render(design).tobytes()
    assert (
        pixels == second.render(design).tobytes() == Renderer(fonts=fonts).render(design).tobytes()
    )
    assert pixels != first.render(Design(160, 40)).tobytes()
    assert first.font_manager is second.font_manager
    assert not first.unresolved_fonts


def test_registry_errors(tmp_path):
    registry = FontRegistry()
    bad = tmp_path / "bad.ttf"
    bad.write_bytes(b"invalid font data")
    with pytest.raises(ValueError):
        registry.add_file(bad)
    assert registry.families() == ()
    with pytest.raises(NotADirectoryError):
        registry.add_directory(bad)


def _sample(family, **kwargs):
    return Design(
        160,
        40,
        [Text(content="Hello", width=160, height=40, font_family=family, id="heading", **kwargs)],
    )


@pytest.mark.parametrize("mode", ["fallback", "warn"])
def test_missing_font_reporting(mode, caplog):
    renderer = Renderer(missing_fonts=mode)
    for _ in range(2):
        renderer.render(_sample("Absent Family 123"))
    assert renderer.unresolved_fonts == {"absent family 123"}
    assert caplog.text.count("Absent Family 123") == (1 if mode == "warn" else 0)


def test_strict_checks_each_span_each_time():
    renderer = Renderer(missing_fonts="error")
    spans = [Span("a"), Span("b", font_family="Missing123")]
    design = Design(100, 60, [Text(content=spans, id="label")])
    for _ in range(2):
        with pytest.raises(MissingFontError, match="Missing123.*label"):
            renderer.render(design)
    renderer.render(_sample(""))
    renderer.render(_sample("Invisible", opacity=0))
    assert renderer.unresolved_fonts == {"missing123"}


def test_invalid_mode():
    with pytest.raises(ValueError, match="missing_fonts"):
        Renderer(missing_fonts="ignore")


def test_system_font():
    import skia

    family = next(iter(skia.FontMgr()), None)
    if not family:
        pytest.skip("No system fonts")
    Renderer(missing_fonts="error").render(_sample(family))


def test_directory_error_and_default_warning(fonts, caplog):

    design = _sample("NoSuchFamily")
    warn = Renderer(fonts=fonts)
    silent = Renderer(fonts=fonts, missing_fonts="fallback")
    assert warn.render(design).tobytes() == silent.render(design).tobytes()
    assert caplog.text.count("NoSuchFamily") == 1
    with pytest.raises(MissingFontError):
        Renderer(fonts=fonts, missing_fonts="error").render(design)


def test_file_and_directory_use_registry_rules(fonts):

    design = _sample("Test_Sans")
    for path in (fonts, fonts / "TestSans.ttf"):
        renderer = Renderer(fonts=path, missing_fonts="error")
        renderer.render(design)
        # Crello's normalizer strips punctuation. Ordinary registries preserve it.
        with pytest.raises(MissingFontError):
            renderer.render(_sample("Test Sans!"))
        assert renderer.unresolved_fonts == {"test sans!"}


def test_bad_font_path_fails_instead_of_using_system_fonts(tmp_path):
    with pytest.raises(FileNotFoundError):
        Renderer(fonts=tmp_path / "missing.ttf")


def test_strict_renderer_recovers_after_registering_family(fonts):
    registry = FontRegistry()
    renderer = Renderer(fonts=registry, missing_fonts="error")
    design = _sample("Test Sans", weight=700, italic=True)
    with pytest.raises(MissingFontError):
        renderer.render(design)
    registry.add_file(fonts / "TestSans.ttf")
    renderer.render(design)
    assert not renderer.unresolved_fonts


def test_registered_bold_face_changes_rendering(fonts, tmp_path):
    from fontTools.ttLib import TTFont

    registry = FontRegistry()
    registry.add_file(fonts / "TestSans.ttf")
    renderer = Renderer(fonts=registry)
    design = _sample("Test Sans", weight=700)
    before = renderer.render(design).tobytes()

    # Give the bold face wider advances so stale font lookups change the pixels.
    bold = TTFont(fonts / "sub" / "TestSans-Bold.ttf")
    for glyph in bold.getGlyphOrder():
        bold["hmtx"][glyph] = (750, 50)
    path = tmp_path / "wide.ttf"
    bold.save(path)
    registry.add_file(path)
    assert renderer.render(design).tobytes() != before


def test_variable_weights(tmp_path):
    import io

    from conftest import make_font
    from fontTools.designspaceLib import DesignSpaceDocument
    from fontTools.ttLib import TTFont
    from fontTools.varLib import build

    doc = DesignSpaceDocument()
    doc.addAxisDescriptor(name="Weight", tag="wght", minimum=300, default=300, maximum=700)
    for weight, advance in [(300, 500), (700, 900)]:
        font = TTFont(io.BytesIO(make_font(weight=weight)))
        font["hmtx"]["g97"] = (advance, 50)
        doc.addSourceDescriptor(font=font, location={"Weight": weight})
    path = tmp_path / "variable.ttf"
    build(doc)[0].save(path)
    registry = FontRegistry()
    registry.add_file(path)
    assert [style.weight for style in registry.styles("GdTest")] == [300, 400, 500, 600, 700]
    renderer = Renderer(registry, missing_fonts="error")
    for weight, width in [(300, 40), (400, 48), (700, 72)]:
        text = Text(
            content="aaaa", font_size=20, font_family="GdTest", weight=weight, width=100, height=50
        )
        assert next(renderer._layout_text(text))[0].LongestLine == pytest.approx(width, abs=0.001)
