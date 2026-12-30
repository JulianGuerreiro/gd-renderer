"""Shared synthetic fonts for deterministic text metrics."""

import io
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))


CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-"


def make_font(family="GdTest", weight=400, chars=CHARS) -> bytes:
    """An upright font with box glyphs that all advance 500 of 1000 units."""
    names = [".notdef", "space"] + [f"g{ord(c)}" for c in chars]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({32: "space", **{ord(c): f"g{ord(c)}" for c in chars}})
    pen = TTGlyphPen(None)
    pen.moveTo((50, 0))
    pen.lineTo((50, 700))
    pen.lineTo((450, 700))
    pen.lineTo((450, 0))
    pen.closePath()
    box = pen.glyph()
    fb.setupGlyf({n: TTGlyphPen(None).glyph() if n == "space" else box for n in names})
    fb.setupHorizontalMetrics({n: (500, 0 if n == "space" else 50) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": "Bold" if weight == 700 else "Regular"})
    fb.setupOS2(
        usWeightClass=weight,
        sTypoAscender=800,
        sTypoDescender=-200,
        usWinAscent=800,
        usWinDescent=200,
    )
    fb.setupPost()
    buf = io.BytesIO()
    fb.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="session")
def font_bytes() -> bytes:
    return make_font()


@pytest.fixture
def fonts(tmp_path):
    nested = tmp_path / "sub"
    nested.mkdir()
    (tmp_path / "TestSans.ttf").write_bytes(make_font("Test Sans"))
    (nested / "TestSans-Bold.ttf").write_bytes(make_font("Test Sans", 700))
    return tmp_path


@pytest.fixture(autouse=True, scope="session")
def subprocess_source():
    # Child interpreters do not inherit pytest's sys.path.
    with pytest.MonkeyPatch.context() as env:
        env.setenv("PYTHONPATH", str(SRC_PATH), prepend=os.pathsep)
        yield


def require_parallel(workers=2):
    method = "spawn" if sys.platform == "darwin" else "fork"
    if workers > 1 and method not in mp.get_all_start_methods():
        pytest.skip(f"Parallel workers require {method} on this platform")


def run_python(code, *args):
    # Isolate fork from libraries that start threads during test collection.
    subprocess.run([sys.executable, "-c", code, *args], check=True, timeout=30)


@pytest.fixture
def renderer(tmp_path, font_bytes):
    from gd_renderer.rendering import Renderer

    path = tmp_path / "test.ttf"
    path.write_bytes(font_bytes)
    return Renderer(path, missing_fonts="error")


def title(**options):
    from dataclasses import replace

    from gd_renderer import Text

    return replace(
        Text(width=30, height=20, content="abcd", font_family="GdTest", font_size=20), **options
    )
