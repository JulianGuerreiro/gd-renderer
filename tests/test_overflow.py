import numpy as np
import pytest
import skia
from conftest import title

from gd_renderer import Design, Span, Text
from gd_renderer.measure import measure_dataset, measure_design, measure_text
from gd_renderer.measure.overflow import breaks, outside_vertical, whole_word_outside
from gd_renderer.rendering import Renderer, TextLayoutOptions


def test_compare_visible_breaks():
    assert breaks("A\nB", [0, 1, 1]) == breaks("A\nB", [0, 0, 1]) == [2]
    assert breaks("A B C", [0, 0, 1, 1, 1]) != breaks("A B C", [0, 0, 0, 0, 1])
    assert breaks("A", []) is None


def test_whole_word_requires_ink_and_no_intersection():
    for word, expected in [
        ([0, 0, 0], False),
        ([200, 1, 0], False),
        ([0, 0, 200], True),
        ([1, 0, 0], True),
    ]:
        assert whole_word_outside(np.array([word]), 1, 2) is expected


def test_last_line_alpha_and_fractional_edge():
    assert outside_vertical(np.array([[0], [3], [2]]), -1, 1.5) == 0.2
    assert outside_vertical(np.array([[1], [3]]), -1, 1) == 0.25
    assert outside_vertical(np.zeros((1, 1)), 0, 1) == 0


@pytest.mark.patched_skia
def test_multiline_and_blank_final_line():
    renderer = Renderer(text_layout=TextLayoutOptions.crello())
    for content, expected in [("A", False), ("A\n", False), ("A\nB", True)]:
        metrics = measure_text(
            Text(x=0, y=0, width=200, height=2, content=content, font_size=30), renderer=renderer
        )
        assert metrics.vertical_line_overflow is expected
        assert metrics.horizontal_word_overflow is False


def test_automatic_overflow_without_line_queries(renderer):
    if hasattr(skia.textlayout.Paragraph, "LineCount"):
        pytest.skip("Requires Skia without line queries")
    design = Design(100, 100, [title(content="ab cd", width=28, height=2), title(width=100)])
    report = measure_design(design, renderer=renderer)
    assert report.elements[0].text.line_breaks is None
    assert report.text_vertical_line_overflow.affected is None
    assert report.elements[0].text.vertical_line_overflow is None
    assert report.summary()["text_vertical_line_overflow_rate"] is None
    clean = Design(100, 100, [title(width=100, height=100)])
    dataset = measure_dataset([design, clean], renderer=renderer)
    assert dataset.summary()["text_vertical_line_overflow_rate"] is None


def test_original_offsets_with_annotated_breaks(renderer):
    renderer.text_layout = TextLayoutOptions(line_break_policy="strict")
    # Remove the stored newline and insert a break before the second 'a'.
    text = title(
        content=(Span("aa\naaa b"), Span("cd", color="#FF0000")),
        width=15,
        height=80,
        line_indices=(0, 1, 1, 1, 1, 1, 1, 1, 1, 1),
    )
    result = measure_text(text, renderer=renderer)
    assert result.line_breaks == (1,)
    assert result.overflowing_words == ((7, 10),)
    assert [text.text[a:b] for a, b in result.overflowing_words] == ["bcd"]


def test_offsets_ignore_blank_lines_and_leading_spaces(renderer):
    text = title(content="ab\n\n  cd\n", width=150, height=150)
    result = measure_text(text, renderer=renderer)
    assert result.line_breaks == (6,)
    assert result.overflowing_words == ()
    empty = measure_design(Design(10, 10, []), renderer=renderer)
    assert empty.text_horizontal_word_overflow.count == 0
    assert empty.text_horizontal_word_overflow.affected == 0
    assert empty.text_horizontal_word_overflow.rate is None


def test_mixed_styles_with_fractional_box(renderer):
    renderer.text_layout = TextLayoutOptions(wrap_mode="none", integer_font_size=True)
    element = title(
        width=15.5,
        height=24.5,
        font_size=20.5,
        content=(Span("abcd "), Span("cd", color="#FF0000"), Span("\nab")),
    )
    result = measure_text(element, renderer=renderer)
    assert result.overflowing_words == ((5, 7),)
    assert result.vertical_line_overflow is True


@pytest.mark.parametrize("fraction, flagged", [(0.2, False), (0.20001, True)])
def test_vertical_overflow_threshold(renderer, monkeypatch, fraction, flagged):
    # Isolate the cutoff from platform-dependent glyph antialiasing.
    from gd_renderer.measure import overflow

    monkeypatch.setattr(overflow, "outside_vertical", lambda *args: fraction)
    renderer.text_layout = TextLayoutOptions(wrap_mode="none")
    result = measure_text(title(content="a\nb", height=2), renderer=renderer)
    assert result.last_line_ink_overflow == fraction
    assert result.vertical_line_overflow is flagged


@pytest.mark.parametrize("spacing", [0, -6])
def test_grouped_word_masks_match_individual_checks(renderer, monkeypatch, spacing):
    from gd_renderer.measure import overflow, pixels

    renderer.text_layout = TextLayoutOptions(wrap_mode="none")
    text = title(content="ab cd " * 35, width=89.5, letter_spacing=spacing)
    raster = pixels._raster
    calls = []

    def counted(*args):
        calls.append(1)
        return raster(*args)

    monkeypatch.setattr(pixels, "_raster", counted)
    result = measure_text(text, renderer=renderer)
    if spacing == 0:
        assert result.horizontal_word_overflow and len(calls) < 20
    monkeypatch.setattr(overflow, "_grouped", lambda *args: None)
    assert result == measure_text(text, renderer=renderer)


@pytest.mark.parametrize(
    "content, count, starts",
    [
        ("ab abcdefghij cd", 3, (3, 14)),
        ("ab\n\nabcdefghijk\n\ncd", 5, (4, 17)),
        ("abcdefghi abcdefghi", 2, (10,)),
    ],
)
def test_isolated_word_metrics(renderer, content, count, starts):
    from gd_renderer.measure import visualize

    text = title(content=content, width=55, height=18)
    metrics = measure_text(text, renderer=renderer)
    assert metrics.line_count == count
    assert metrics.line_breaks == starts
    assert metrics.overflowing_words == ()
    assert metrics.ink_overflow > 0
    assert metrics.last_line_ink_overflow == 1
    design = Design(160, 120, [text])
    assert measure_design(design, renderer=renderer).elements[0].text == metrics
    line = visualize(design, renderer=renderer, mode="overflow", overflow="line", labels=False)
    word = visualize(design, renderer=renderer, mode="overflow", overflow="word", labels=False)
    assert line.tobytes() != word.tobytes()


@pytest.mark.patched_skia
def test_wrapped_offsets_across_sections(renderer):
    text = title(content="ab cd ef gh abcdefghijk ab cd ef gh", width=55, height=None)
    metrics = measure_text(text, renderer=renderer)
    assert metrics.line_breaks == (6, 12, 24, 30)
    assert metrics.intrinsic_width == 350
    assert metrics.line_count == 5
    assert metrics.bbox_height == 100
    assert metrics.vertical_line_overflow is False


def test_many_isolated_words_match_individual_masks(renderer, monkeypatch):
    from gd_renderer.measure import overflow

    text = title(content=" ".join(["abcdefgh"] * 64), width=55, height=None)
    grouped = measure_text(text, renderer=renderer)
    monkeypatch.setattr(overflow, "_grouped", lambda *args: None)
    assert grouped == measure_text(text, renderer=renderer)
    assert grouped.line_count == 64
    assert grouped.overflowing_words == ()
