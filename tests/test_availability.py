from dataclasses import replace

import skia

from gd_renderer import Design, Text
from gd_renderer.measure import measure_dataset
from gd_renderer.utils.diagnostics import diagnostics


def test_unknown_is_not_a_negative():
    d = Design(100, 100, [Text(content="a", font_size=20)])
    results = measure_dataset([d, d, Design(10, 10, [])])
    first, *rest = results.reports
    e = first.elements[0]
    unknown = replace(e.text, vertical_line_overflow=None)
    partial = replace(first, elements=(replace(e, text=unknown),))
    row = replace(results, reports=(partial, *rest)).summary()
    assert row["designs_with_text_ink"] == 2
    assert row["text_vertical_line_overflow_available_designs"] == 1
    assert row["text_vertical_line_overflow_rate"] is None
    assert row["text_horizontal_word_overflow_available_designs"] == 2
    expected = (
        "Available" if hasattr(skia.textlayout.Paragraph, "getLineNumberAt") else "Unavailable"
    )
    assert "Line queries    " + expected in diagnostics()
