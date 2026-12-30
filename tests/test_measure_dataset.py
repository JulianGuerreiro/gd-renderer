import csv
import json

from conftest import require_parallel, run_python, title

from gd_renderer import Design
from gd_renderer.measure import measure_dataset, measure_design
from gd_renderer.rendering import TextLayoutOptions


def test_dataset(renderer, tmp_path):
    data = [Design(40, 20, [title()], id="first"), Design(40, 20, [], id="second")]
    r = measure_dataset(data, renderer=renderer, max_size=20)
    assert r.summary()["text_ink_overflow_rate"] == 1
    r.to_json(tmp_path / "report.json")
    r.to_csv(tmp_path / "report.csv")
    assert (
        json.loads((tmp_path / "report.json").read_text())["reports"][0]["elements"][0]["text"][
            "ink_overflow"
        ]
        == r.reports[0].elements[0].text.ink_overflow
    )
    assert [
        row["id"] for row in csv.DictReader((tmp_path / "report.csv").read_text().splitlines())
    ] == ["first", "second"]
    assert measure_dataset([]).summary() == {"designs": 0}


def test_overflow_summary_excludes_empty_masks(renderer):
    elements = [title(), title(width=80, height=60), title(opacity=0), title(content="")]
    report = measure_design(Design(100, 100, elements), renderer=renderer)
    for e in report.elements[2:]:
        assert e.text.ink_overflow is None
        assert e.ink_coverage == 0
    overflow = report.text_ink_overflow
    assert (overflow.count, overflow.affected, overflow.rate) == (2, 1, 0.5)
    assert overflow.mean == report.elements[0].text.ink_overflow / 2
    assert report.summary()["text_ink_overflow_mean"] == overflow.mean
    assert report.summary()["text_ink_overflow_rate"] == overflow.rate


def test_directional_overflow(renderer, tmp_path):
    renderer.text_layout = TextLayoutOptions(wrap_mode="none")
    partial = title(width=15, height=2)
    outside = title(content="abcd abcd", width=15, height=2, angle=45)
    vertical = title(content="ab\ncd", width=100, height=2)
    blank = title(content="ab\n", width=100, height=2)
    hidden = title(opacity=0)
    design = Design(200, 200, [partial, outside, vertical, blank, hidden])
    dataset = measure_dataset([design], renderer=renderer)
    report = dataset.reports[0]
    metrics = [e.text for e in report.elements]
    assert [m.horizontal_word_overflow for m in metrics] == [False, True, False, False, None]
    assert [m.vertical_line_overflow for m in metrics] == [False, False, True, False, None]
    assert [m.last_line_ink_overflow for m in metrics] == [0, 0, 1, 0, None]
    for flags in (report.text_horizontal_word_overflow, report.text_vertical_line_overflow):
        assert (flags.count, flags.affected, flags.rate) == (4, 1, 0.25)
    assert dataset.summary()["text_vertical_line_overflow_rate"] == 0.25
    dataset.to_json(tmp_path / "report.json")
    dataset.to_csv(tmp_path / "report.csv")
    data = json.loads((tmp_path / "report.json").read_text())
    assert data["reports"][0]["elements"][1]["text"]["horizontal_word_overflow"] is True
    elements = data["reports"][0]["elements"]
    assert elements[1]["text"]["overflowing_words"] == [[5, 9]]
    assert elements[2]["text"]["line_breaks"] == [3]
    assert elements[4]["is_invisible"] is True
    with (tmp_path / "report.csv").open() as stream:
        row = next(csv.DictReader(stream))
        assert float(row["text_horizontal_word_overflow_rate"]) == 0.25
        assert float(row["text_vertical_line_overflow_rate"]) == 0.25


def test_parallel_measurement_matches_serial():
    require_parallel()
    run_python("""
from gd_renderer import Design, Rectangle, Text
from gd_renderer.rendering import Renderer
from gd_renderer.measure import measure_dataset
data = [Design(40, 20, [Rectangle(width=30, height=20, x=x)]) for x in (0, 15)]
assert measure_dataset(data, workers=2, max_size=20) == measure_dataset(data, max_size=20)
renderer = Renderer(missing_fonts="fallback")
text = Text(width=40, height=20, content="Hi", font_family="Absent A123")
measure_dataset([Design(40, 20, [text])] * 2, renderer=renderer, workers=2)
assert renderer.unresolved_fonts == {"absent a123"}
""")
