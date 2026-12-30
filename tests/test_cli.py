import subprocess
import sys

import pytest
import skia
from conftest import require_parallel

from gd_renderer import Design, Image, Rectangle, Text, cli
from gd_renderer.rendering import Renderer


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["gd-render", *map(str, args)])
    cli.main()


@pytest.fixture
def card(tmp_path):
    path = tmp_path / "card.json"
    Design(40, 20, [Rectangle(width=30, height=20, color="#123456")]).save(path)
    return path


@pytest.mark.parametrize("suffix,limit", [("png", None), ("webp", 20)])
def test_single(monkeypatch, card, suffix, limit, capsys):
    output = card.parent / "new" / f"image.{suffix}"
    options = ["--max-size", limit] if limit else []
    invoke(monkeypatch, card, "--output", output, *options)
    assert capsys.readouterr().out.startswith("Rendered 1 design in ")
    assert output.read_bytes().startswith(b"RIFF" if limit else b"\x89PNG")
    expected = Renderer().render(Design.load(card), max_size=limit)
    assert skia.Image.open(str(output)).tobytes() == expected.tobytes()


@pytest.mark.parametrize("args", [[], ["--max-size", "0"], ["--workers", "-1"]])
def test_invalid_arguments(monkeypatch, card, args):
    with pytest.raises(SystemExit) as error:
        invoke(monkeypatch, card, *(["-o", "a.png", *args] if args else []))
    assert error.value.code == 2


def test_strict_fonts(monkeypatch, card, font_bytes, capsys):
    target = card.with_suffix(".png")
    Design(100, 40, [Text(width=100, height=40, content="abc", font_family="GdTest")]).save(card)
    font = card.with_suffix(".ttf")
    with pytest.raises(SystemExit):
        invoke(monkeypatch, card, "-o", target, "--strict-fonts")
    assert "Missing font family" in capsys.readouterr().err
    assert not target.exists()
    font.write_bytes(font_bytes)
    invoke(monkeypatch, card, "-o", target, "--strict-fonts", "--fonts", font)
    assert target.is_file()


@pytest.mark.parametrize("workers", [1, 2])
def test_directory(card, workers):
    require_parallel(workers)
    folder = card.parent
    image = Renderer().render(Design.load(card))
    Design(40, 20, [Image(width=40, height=20, image=image)]).save(
        folder / "second.JSON", assets_dir="assets"
    )
    (folder / "assets" / "ignored.json").write_text("invalid")
    output = folder / "out"
    result = subprocess.run(
        [sys.executable, "-m", "gd_renderer.cli", folder, "-o", output, "--workers", str(workers)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith("Rendered 2 designs in ")
    assert sorted(p.name for p in output.iterdir()) == ["card.png", "second.png"]
    assert (output / "card.png").read_bytes() == (output / "second.png").read_bytes()


def test_collision_before_writing(monkeypatch, card):
    other = card.with_suffix(".JSON")
    if other.exists():
        pytest.skip("Case insensitive filesystem")
    other.write_bytes(card.read_bytes())
    output = card.parent / "out"
    with pytest.raises(SystemExit):
        invoke(monkeypatch, card.parent, "-o", output)
    assert not output.exists()


def test_output_symlink(monkeypatch, card):
    output = card.with_suffix(".png")
    output.symlink_to(card)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, card, "-o", output)
    assert output.is_symlink()


def test_invalid_document_preserves_output(monkeypatch, card, capsys):
    card.write_text("invalid")
    target = card.with_suffix(".png")
    target.write_bytes(b"previous")
    with pytest.raises(SystemExit):
        invoke(monkeypatch, card, "-o", target)
    assert "card.json" in capsys.readouterr().err
    assert target.read_bytes() == b"previous"


@pytest.mark.parametrize("case", ["missing", "empty", "format"])
def test_invalid_paths(monkeypatch, card, case):
    empty = card.parent / "empty"
    empty.mkdir()
    source = {"missing": empty / "missing.json", "empty": empty, "format": card}[case]
    with pytest.raises(SystemExit):
        invoke(monkeypatch, source, "-o", card.parent / "result.jpg")


@pytest.mark.parametrize("option", ["--check", "--version"])
def test_runtime_options(monkeypatch, capsys, option):
    with pytest.raises(SystemExit) as result:
        invoke(monkeypatch, option)
    assert result.value.code == 0
    output = capsys.readouterr().out
    assert "gd-renderer " in output
    if option == "--check":
        assert skia.__version__ in output
        assert "Line heights" in output
        assert "19.5 px" in output


@pytest.mark.parametrize(
    "height, mode", [(20, "Rounded"), (19.5, "Fractional"), (18, "Unexpected")]
)
def test_diagnostics(monkeypatch, height, mode):
    from gd_renderer.utils import diagnostics

    monkeypatch.setattr(diagnostics, "line_height", lambda: height)
    monkeypatch.setattr(diagnostics, "default_encoder", lambda: None)
    output = diagnostics.diagnostics()
    assert f"{mode} ({height:g} px" in output
    assert "Encoding        Skia" in output


def test_crello_layout(monkeypatch, card, font_bytes):
    font = card.with_suffix(".ttf")
    font.write_bytes(font_bytes)
    text = Text(width=35, height=20, content="ab cd ef", font_family="GdTest", font_size=20)
    Design(100, 60, [text], background=None).save(card)
    output = card.with_suffix(".png")
    invoke(monkeypatch, card, "-o", output, "--fonts", font)
    assert skia.Image.open(str(output)).toarray()[20:, :, 3].any()
    invoke(monkeypatch, card, "-o", output, "--fonts", font, "--crello")
    assert not skia.Image.open(str(output)).toarray()[20:, :, 3].any()
