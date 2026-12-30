"""The test font advances half an em per character."""

import pytest
from conftest import title

from gd_renderer import Span
from gd_renderer.measure import measure_text
from gd_renderer.rendering import TextLayoutOptions


@pytest.mark.parametrize(
    "content, lines",
    [
        ("Kid-Friendly", 2),
        ("by", 1),
        ("a bc def", 3),
        ([Span("ab Fri"), Span("endly", color="#FF0000")], 2),
    ],
)
def test_word_wrap_keeps_words_intact(renderer, content, lines):
    result = measure_text(title(content=content, width=5), renderer=renderer)
    assert result.line_count == lines


def test_trim_first_line_removes_half_leading(renderer):
    text = title(line_spacing=1.5, width=80)
    top = measure_text(text, renderer=renderer).ink_bbox.top
    renderer.text_layout = TextLayoutOptions(trim_first_line=True)
    assert top - measure_text(text, renderer=renderer).ink_bbox.top == 5


@pytest.mark.parametrize("width, spacing", [(200, 40), (200.75, 5.5)])
def test_crello_centers_tracked_text(renderer, width, spacing):
    renderer.text_layout = TextLayoutOptions.crello()
    text = title(content="AB", width=width, align="center", letter_spacing=spacing)
    ink = measure_text(text, renderer=renderer).ink_bbox
    # The centered advance includes the trailing letter spacing.
    assert (ink.left + ink.right + spacing) / 2 == pytest.approx(width / 2, abs=1)


@pytest.mark.parametrize(
    "width, crello, lines", [(52.75, True, 2), (52.25, True, 3), (52.75, False, 3)]
)
def test_fractional_line_fit(renderer, width, crello, lines):
    if crello:
        renderer.text_layout = TextLayoutOptions.crello()
    text = title(content="ab cd\nef", font_size=21, width=width, height=42)
    assert measure_text(text, renderer=renderer).line_count == lines


@pytest.mark.parametrize(
    "field",
    ["wrap_mode", "line_break_policy", "crello_spacing", "integer_font_size", "trim_first_line"],
)
def test_invalid_layout_option(field):
    with pytest.raises(ValueError, match=field):
        TextLayoutOptions(**{field: "invalid"})


@pytest.mark.parametrize("mode, lines", [("word", 1), ("character", 2), ("none", 1)])
def test_long_word(renderer, mode, lines):
    renderer.text_layout = TextLayoutOptions(wrap_mode=mode)
    result = measure_text(title(content="abcdef", width=35), renderer=renderer)
    assert result.line_count == lines
    assert (result.ink_bbox.right > 35) == (lines == 1)


def test_no_wrap_preserves_explicit_lines(renderer):
    renderer.text_layout = TextLayoutOptions(wrap_mode="none")
    assert measure_text(title(content="ab cd\nef gh"), renderer=renderer).line_count == 2
    runs = (Span("abc"), Span("def", font_size=30))
    assert measure_text(title(content=runs), renderer=renderer).line_count == 1


@pytest.mark.parametrize(
    "content, indices, width, policy, lines",
    [
        ("abcd", (0, 0, 1, 1), 100, "auto", 1),
        ("abcd", (0, 0, 1, 1), 100, "prefer", 2),
        ("abcdef", (0,) * 6, 35, "prefer", 2),
        ("abcdef", (0,) * 6, 35, "strict", 1),
        ("abc", (0, 1, 0), 100, "strict", 3),
    ],
)
def test_supplied_breaks(renderer, content, indices, width, policy, lines):
    renderer.text_layout = TextLayoutOptions(wrap_mode="character", line_break_policy=policy)
    text = title(content=content, line_indices=indices, width=width, height=60)
    assert measure_text(text, renderer=renderer).line_count == lines


@pytest.mark.parametrize("indices", [(0,), (0, 0, 0), (-1, 0), (0, 1.5)])
def test_malformed_line_indices(renderer, indices):
    text = title(content="ab", line_indices=indices)
    renderer.text_layout = TextLayoutOptions(line_break_policy="strict")
    with pytest.raises(ValueError, match="line_indices"):
        measure_text(text, renderer=renderer)
    renderer.text_layout = TextLayoutOptions(line_break_policy="prefer")
    assert measure_text(text, renderer=renderer).line_count == 1


@pytest.mark.parametrize(
    "sample",
    ["မြန်မာ", "ខ្មែរ", "ລາວ", "한국어", "😀", "夏祭り", "中文", "ภาษาไทย", "ab—cd", "ab–cd"],
)
def test_unicode_wrapping(tmp_path, sample):
    from conftest import make_font

    from gd_renderer.rendering import Renderer

    path = tmp_path / "sample.ttf"
    path.write_bytes(make_font(chars="".join(dict.fromkeys(sample))))
    renderer = Renderer(path, missing_fonts="error")
    text = title(content=sample * 10, width=80, height=40)
    for options in (TextLayoutOptions(), TextLayoutOptions.crello()):
        renderer.text_layout = options
        paragraph = next(renderer._layout_text(text))[0]
        assert paragraph.LongestLine <= text.width


@pytest.mark.parametrize("align", ["left", "center", "right", "justify"])
def test_oversized_word_keeps_neighboring_lines_at_box_width(renderer, align):
    import skia
    from conftest import title

    from gd_renderer import Design, Span

    text = title(
        content=[Span("ab cd ef gh abcd"), Span("efghijk", color="#ff0000"), Span(" ab cd ef gh")],
        width=55,
        height=None,
        align=align,
    )
    design = Design(160, 120, [text])
    resolved = renderer.resolve(design)
    assert resolved.elements[0].height == 100
    assert renderer.render(design).tobytes() == renderer.render(resolved).tobytes()
    pixels = renderer.render(design).toarray(colorType=skia.kRGBA_8888_ColorType)
    assert (pixels[50, 85, :3] == [255, 0, 0]).all()
    assert (pixels[:40, 55:, :3] == 255).all()
    assert (pixels[60:, 55:, :3] == 255).all()
