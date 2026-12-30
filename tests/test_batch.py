import sys

import pytest
import skia
from conftest import require_parallel, run_python

from gd_renderer import Design, Rectangle
from gd_renderer.rendering import BatchRenderer, Renderer


@pytest.mark.parametrize("workers", [1, 2])
def test_batch_writes_ordered_pixels(tmp_path, workers):
    require_parallel(workers)
    designs = [
        Design(32, 24, [Rectangle(width=20, height=12, color=color)])
        for color in ("#124578", "#abcdef", "#000000")
    ]
    renderer = Renderer()
    batch = BatchRenderer(workers, renderer=renderer)
    if workers == 1:
        assert batch.render(designs, tmp_path, max_size=16) == len(designs)
    else:
        for index, design in enumerate(designs):
            design.save(tmp_path / f"{index}.json")
        run_python(
            """
from pathlib import Path
import sys
from gd_renderer import Design
from gd_renderer.rendering import BatchRenderer
root = Path(sys.argv[1])
designs = [Design.load(p) for p in sorted(root.glob("*.json"))]
assert BatchRenderer(2).render(designs, root, max_size=16) == len(designs)
""",
            str(tmp_path),
        )
    for index, design in enumerate(designs):
        image = skia.Image.open(str(tmp_path / f"{index:06d}.png"))
        assert image.tobytes() == renderer.render(design, max_size=16).tobytes()
    assert batch.render([], tmp_path) == 0


def test_custom_design_dataset(tmp_path):
    from gd_renderer.datasets import DesignDataset

    class Cards:
        def __len__(self):
            return 2

        def __getitem__(self, index):
            return Design(index + 1, 5, [])

    cards: DesignDataset = Cards()
    assert BatchRenderer().render(cards, tmp_path) == 2
    assert skia.Image.open(str(tmp_path / "000001.png")).width() == 2


def test_missing_worker_method(monkeypatch, tmp_path):
    monkeypatch.setattr("multiprocessing.get_all_start_methods", lambda: [])
    with pytest.raises(RuntimeError, match="workers=1"):
        BatchRenderer(2).render([Design(2, 2, [])], tmp_path)


@pytest.mark.parametrize("workers", [0, -1, True, 1.5])
def test_invalid_worker_count_even_for_empty_dataset(workers):
    from gd_renderer.measure import measure_dataset

    with pytest.raises(ValueError, match="workers"):
        BatchRenderer(workers)
    with pytest.raises(ValueError, match="workers"):
        measure_dataset([], workers=workers)


def test_changed_worker_count_is_validated(tmp_path):
    batch = BatchRenderer()
    batch.workers = 0
    with pytest.raises(ValueError, match="workers"):
        batch.render([], tmp_path)


def test_batch_writes_webp(tmp_path):
    designs = [Design(8, 8, [Rectangle(width=4, height=4)])]
    assert BatchRenderer().render(designs, tmp_path, image_format="webp") == 1
    assert (tmp_path / "000000.webp").read_bytes()[8:12] == b"WEBP"
    assert not list(tmp_path.glob("*.png"))
    with pytest.raises(ValueError, match="image_format"):
        BatchRenderer().render(designs, tmp_path, image_format="jpg")


def test_batch_collects_missing_fonts(tmp_path, font_bytes):
    require_parallel()
    font = tmp_path / "test.ttf"
    font.write_bytes(font_bytes)
    run_python(
        """
import sys
from gd_renderer import Design, Text
from gd_renderer.fonts import FontRegistry
from gd_renderer.rendering import BatchRenderer, Renderer

registry = FontRegistry()
renderer = Renderer(fonts=registry, missing_fonts="fallback")
designs = [
    Design(40, 40, [Text(width=40, height=40, content="Hi", font_family=family)])
    for family in ("GdTest", "Absent B123")
]
batch = BatchRenderer(2, renderer=renderer)
assert batch.render(designs, sys.argv[1]) == 2
assert renderer.unresolved_fonts == {"gdtest", "absent b123"}
registry.add_file(sys.argv[2])
assert batch.render(designs, sys.argv[1]) == 2
assert renderer.unresolved_fonts == {"absent b123"}
""",
        str(tmp_path),
        str(font),
    )


def test_spawn_image_pixels(tmp_path, monkeypatch):
    from gd_renderer import Image

    monkeypatch.setattr(sys, "platform", "darwin")
    pixels = bytes([70, 8, 30, 128] * 16)
    image = skia.Image.frombytes(pixels, (4, 4), colorSpace=skia.ColorSpace.MakeSRGB())
    design = Design(4, 4, [Image(width=4, height=4, image=image)])
    BatchRenderer(2).render([design, design], tmp_path)
    expected = Renderer().render(design)
    assert skia.Image.open(str(tmp_path / "000001.png")).tobytes() == expected.tobytes()
