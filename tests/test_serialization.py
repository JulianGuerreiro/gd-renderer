import json
from dataclasses import replace

import pytest
import skia

from gd_renderer import Design, Ellipse, Image, Rectangle, Span, Text
from gd_renderer.rendering import Renderer


def sample():
    surface = skia.Surface(12, 8)
    surface.getCanvas().clear(0x88774422)
    image = Image(image=surface.makeImageSnapshot(), width=30, height=30, source_type="SvgElement")
    return Design(
        160,
        100,
        [
            image,
            replace(image, x=35),
            Rectangle(width=50, height=25, radius=4, angle=13, opacity=0.5),
            Ellipse(width=10, height=10, x=80, color="#33AABB80"),
            Text(
                width=120,
                height=50,
                y=30,
                content=[Span("A"), Span("é", weight=700)],
                line_indices=(0, 0),
                id="caption",
            ),
            Text(width=120, height=20, y=80, content="Plain text"),
        ],
        background=None,
        id="test",
    )


@pytest.mark.parametrize("folder", [None, "assets"])
def test_save_load_move_and_render(tmp_path, folder):
    original = sample()
    path = tmp_path / "bundle" / "card.json"
    original.save(path, assets_dir=folder)
    data = json.loads(path.read_text())
    assert "version" not in data
    assert "é" in path.read_text()
    if folder:
        assert len(list((path.parent / folder).glob("*.png"))) == 1
    else:
        assert "png_base64" in data["elements"][0]["image"]
    moved = path.parent.rename(tmp_path / "moved")
    restored = Design.load(moved / path.name)
    assert restored.id == original.id and restored.background is None
    assert restored.elements[2:] == original.elements[2:]
    assert restored.elements[0].source_type == "SvgElement"
    assert restored.elements[0].image is restored.elements[1].image
    renderer = Renderer()
    assert renderer.render(original).tobytes() == renderer.render(restored).tobytes()


@pytest.mark.parametrize(
    "update",
    [
        {"version": 1},
        {"elements": [{"type": "unknown"}]},
        {"unexpected": 1},
        {"width": 0},
        {"height": float("nan")},
        {"elements": [{"type": "text", "content": [{}], "width": 10, "height": 10}]},
    ],
)
def test_reject_invalid_document(tmp_path, update):
    path = tmp_path / "test.json"
    data = dict(width=1, height=1, elements=[])
    path.write_text(json.dumps(data | update))
    with pytest.raises(ValueError):
        Design.load(path)


@pytest.mark.parametrize(
    "source",
    [
        {"png_base64": "bad!"},
        {"png_base64": "AAAA"},
        {"path": "missing.png"},
        {"path": "../outside.png"},
        {"path": "/absolute.png"},
        {"path": "https://example.com/x"},
    ],
)
def test_invalid_image_sources(tmp_path, source):
    path = tmp_path / "test.json"
    element = dict(type="image", image=source, width=1, height=1)
    path.write_text(json.dumps(dict(width=1, height=1, elements=[element])))
    with pytest.raises(ValueError):
        Design.load(path)


def test_asset_link_cannot_escape_document(tmp_path):
    root = tmp_path / "doc"
    root.mkdir()
    (root / "assets").symlink_to(tmp_path, target_is_directory=True)
    path = root / "card.json"
    with pytest.raises(ValueError, match="escapes"):
        sample().save(path, assets_dir="assets")
    assert not path.exists()


def test_invalid_save_preserves_document(tmp_path):
    path = tmp_path / "card.json"
    sample().save(path)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        replace(sample(), background="red").save(path)
    assert path.read_bytes() == before


def test_memory_round_trip_uses_same_document_as_file(tmp_path):
    design = sample()
    path = tmp_path / "design.json"
    design.save(path)
    data = design.to_dict()
    payload = design.to_json()
    assert payload + "\n" == path.read_text()
    assert json.loads(payload) == data
    renderer = Renderer()
    expected = renderer.render(design).tobytes()
    for restored in (Design.from_dict(data), Design.from_json(payload)):
        assert renderer.render(restored).tobytes() == expected
    assert data == json.loads(payload)
    data["elements"][4]["content"][0]["content"] = "changed"
    assert design.elements[4].text == "Aé"


def test_memory_rejects_external_assets(tmp_path):
    path = tmp_path / "design.json"
    sample().save(path, assets_dir="assets")
    with pytest.raises(ValueError, match="Design.load"):
        Design.from_json(path.read_text())


def test_dict_preserves_indices():
    design = Design(100, 40, [Text(width=100, height=40, content="abc", line_indices=(0, 0, 1))])
    data = design.to_dict()
    assert data["elements"][0]["line_indices"] == [0, 0, 1]
    assert Design.from_dict(data) == design


def test_reject_nonfinite_dict_values():
    data = sample().to_dict()
    data["elements"][0]["x"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        Design.from_dict(data)


@pytest.mark.parametrize("field,value", [("id", 42), ("italic", "false"), ("font_family", 5)])
def test_document_rejects_mistyped_text_fields(field, value):
    data = Design(40, 20, [Text(content="abc", width=40, height=20)]).to_dict()
    data["elements"][0][field] = value
    with pytest.raises(ValueError, match="Invalid design"):
        Design.from_dict(data)


def test_saved_files_follow_the_umask(tmp_path):
    import os
    import stat

    path = tmp_path / "doc.json"
    original = os.umask(0o077)
    try:
        sample().save(path, assets_dir="assets")
        for output in [path, *(tmp_path / "assets").iterdir()]:
            assert stat.S_IMODE(output.stat().st_mode) == 0o600
        os.umask(0o022)
        sample().save(path)
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        other = tmp_path / "other.json"
        sample().save(other)
        assert stat.S_IMODE(other.stat().st_mode) == 0o644
    finally:
        os.umask(original)
