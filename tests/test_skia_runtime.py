"""Check the native runtime in a child process so shutdown failures are visible."""

import subprocess
import sys

import pytest


@pytest.mark.patched_skia
def test_fractional_line_height_and_clean_shutdown():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from gd_renderer.utils.diagnostics import line_height

if abs(line_height() - 19.5) > 0.005:
    raise RuntimeError("Expected two 19.5 px lines. Check patched Skia in docs/guides/patched-skia.rst")
""",
        ],
        check=True,
    )


@pytest.mark.patched_skia
def test_automatic_final_line():
    from gd_renderer import Text
    from gd_renderer.measure import measure_text

    metrics = measure_text(Text(content="café café", width=75, height=4, font_size=28))
    assert metrics.line_count == 2
    assert metrics.line_breaks == (5,)
    assert metrics.vertical_line_overflow is True
    assert metrics.last_line_ink_overflow == 1
