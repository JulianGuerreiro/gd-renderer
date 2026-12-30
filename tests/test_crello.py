from unittest.mock import Mock

import pytest
import skia

from gd_renderer import Image, Span, Text
from gd_renderer.rendering import Renderer

datasets = pytest.importorskip("datasets")
pytest.importorskip("PIL")
pytest.importorskip("huggingface_hub")

from gd_renderer.datasets import Crello, crello  # noqa: E402
from gd_renderer.datasets.crello import _group_character_spans, for_rendering, rendering_rows  # noqa: E402


@pytest.fixture
def card(monkeypatch):
    surface = skia.Surface(2, 2)
    surface.getCanvas().clear(skia.ColorWHITE)
    png = bytes(surface.makeImageSnapshot().encodeToData())
    row = dict(
        id="card",
        canvas_width=160,
        canvas_height=60,
        type=[0, 1],
        font=[None, 0],
        text_align=[None, 0],
        left=[0.0, 0.0],
        top=[0, 0],
        width=[160, 160],
        height=[60, 60],
        opacity=[1.0, 1.0],
        angle=[0, 0],
        image=[{"bytes": png, "path": None}, None],
        text=["", "ßab"],
        capitalize=[False, True],
        font_size=[0, 32],
        letter_spacing=[0, 0.5],
        line_height=[0, 1.2],
        text_color=[[], ["rgba(255,0,0,0.5)", "#0000FF", "#0000FF"]],
        font_bold=[[], [True, False, False]],
        font_italic=[[], [True, False, False]],
        text_line=[[], [0, 1, 1]],
    )
    features = datasets.Dataset.from_list([row]).features
    features["image"] = datasets.List(datasets.Image(decode=False))
    for key, names in {
        "type": ["SvgElement", "TextElement"],
        "font": ["DejaVu Sans"],
        "text_align": ["center"],
    }.items():
        features[key] = datasets.List(datasets.ClassLabel(names=names))
    monkeypatch.setattr(
        crello,
        "load_split",
        lambda split, revision: datasets.Dataset.from_list([row], features=features),
    )
    return row


def test_import_edit_and_render_styled_design(card):
    decoder = Mock()
    decoder.decode.return_value = None
    data = Crello(png_decoder=decoder)
    assert len(data) == 1
    design = data[0]
    decoder.decode.assert_called_once()
    image, title = design.elements
    assert isinstance(image, Image) and image.image.width() == 2
    assert image.source_type == "SvgElement"
    assert isinstance(title, Text) and title.text == "SSAB"
    assert title.id == "card_text_1" and title.line_indices == (0, 0, 1, 1)
    assert title.color == "#FF000080" and title.weight == 700 and title.italic
    assert title.content == (Span("SS"), Span("AB", color="#0000FF", weight=400, italic=False))
    renderer = Renderer()
    expected = renderer.render(design).tobytes()
    assert [renderer.render(d).tobytes() for d in data] == [expected]
    changed = design.update_element(1, color="#00FF00")
    assert renderer.render(changed).tobytes() != expected


@pytest.mark.parametrize("field,value", [("width", 0), ("height", None), ("left", float("inf"))])
def test_skip_invalid_box(card, field, value):
    card[field][1] = value
    assert len(Crello()[0].elements) == 1


@pytest.mark.parametrize(
    "value,expected", [(None, 1), (float("nan"), 1), (-0.5, 0), (0.4, 0.4), (1.5, 1)]
)
def test_opacity(card, value, expected):
    card["opacity"] = [1.0, value]
    assert Crello()[0].elements[1].opacity == expected


@pytest.mark.parametrize("indexed", [False, True])
def test_rendering_rows_preserve_logical_order_and_image_bytes(indexed):
    rows = datasets.Dataset.from_dict(
        {
            "id": list(range(15)),
            "image": [
                [{"bytes": bytes([i]), "path": "sample.png" if i == 0 else None}, None]
                for i in range(15)
            ],
            "text_color": [[["#ffffff", None]] for _ in range(15)],
            "group": [1] * 15,
            "color": ["unused"] * 15,
        }
    )
    if indexed:
        rows = rows.select([14, 3, 5, 3, 7, 2, 0, 8, 10, 6, 11, 4, 1])
    view = for_rendering(rows)
    assert view[0]["image"] == rows[0]["image"]
    assert set(view.column_names) == {"id", "image", "text_color"}
    assert list(rendering_rows(view, 2, 12)) == [view[i] for i in range(2, 12)]
    assert list(rendering_rows(view, 4, 4)) == []


def test_repeated_colors_preserve_style_boundaries():
    red = "rgba(255, 0, 0, 1)"
    spans, bold, _, colors = _group_character_spans(
        "abcdef",
        [False, False, True, True, True, True],
        [],
        [red, "#ff0000", red, red, "transparent", red],
    )
    assert spans == [[0, 2], [2, 4], [4, 5], [5, 6]]
    assert bold == [False, True, True, True]
    assert colors == [0xFFFF0000, 0xFFFF0000, 0, 0xFFFF0000]
