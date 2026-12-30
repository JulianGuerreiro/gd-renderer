import pytest
import skia

from gd_renderer.fonts import repair as fonts


def test_unflagged_italic_face_is_flagged(font_bytes):
    """A face the font pickle calls italic is marked italic, so Skia picks it."""
    typeface = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(font_bytes))
    assert not typeface.isItalic()

    fixed, fixed_bytes = fonts._flag_italic_if_unmarked(
        typeface, font_bytes, {"fontStyle": "italic"}
    )
    assert fixed.isItalic()
    assert fixed_bytes != font_bytes

    same, same_bytes = fonts._flag_italic_if_unmarked(
        typeface, font_bytes, {"fontStyle": "regular"}
    )
    assert same is typeface and same_bytes is font_bytes


def test_crello_conversion_and_manifest(tmp_path, font_bytes):
    import json
    import pickle

    from gd_renderer.datasets import load_crello_fonts
    from gd_renderer.rendering import Renderer
    from scripts.convert_crello_fonts import convert

    archive = tmp_path / "fonts.pickle"
    archive.write_bytes(
        pickle.dumps(
            {"Display": [dict(bytes=font_bytes, fontFamily="Display Alias", fontStyle="normal")]}
        )
    )
    with pytest.raises(ValueError, match="Unsupported font file"):
        Renderer(fonts=archive)
    root = tmp_path / "fonts"
    assert convert(archive, root) == 1
    with pytest.raises(FileExistsError):
        convert(archive, root)
    archive.unlink()
    registry = load_crello_fonts(root)
    assert registry.has("Display") and registry.has("Display Alias")
    assert registry.styles("Display") == registry.styles("Display Alias") != ()
    face = next(root.glob("*.ttf"))
    assert face.read_bytes() == font_bytes
    face.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="checksum"):
        load_crello_fonts(root)
    manifest = root / "crello-fonts.json"
    data = json.loads(manifest.read_text())
    assert isinstance(data, list) and len(data) == 1
    data[0]["file"] = "../outside.ttf"
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="filename"):
        load_crello_fonts(root)


def test_converter_rejects_globals(tmp_path):
    import pickle

    from scripts.convert_crello_fonts import convert

    archive = tmp_path / "fonts.pickle"
    archive.write_bytes(pickle.dumps(eval))
    with pytest.raises(pickle.UnpicklingError):
        convert(archive, tmp_path / "fonts")
    assert not (tmp_path / "fonts").exists()


@pytest.mark.parametrize("payload", ["[]", "{}", "null", "[null]", '[{"file": "abc.ttf"}]'])
def test_invalid_manifest(tmp_path, payload):
    from gd_renderer.datasets import load_crello_fonts

    (tmp_path / "crello-fonts.json").write_text(payload)
    with pytest.raises(ValueError, match="Invalid Crello font manifest"):
        load_crello_fonts(tmp_path)
