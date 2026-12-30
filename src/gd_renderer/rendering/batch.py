"""Render a dataset to numbered image files."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from ..io.output import IMAGE_FORMATS, write_image
from ..utils.executor import _execute, _validate_workers
from .renderer import Renderer, validate_max_size

if TYPE_CHECKING:
    from ..datasets import DesignDataset


class BatchRenderer:
    """Write a sized, indexable collection of designs as numbered PNG or WebP files.

    Parameters
    ----------
    workers
        Number of processes. Use one for serial rendering. With spawn, guard
        parallel calls with the Python main entry point check.
    start_method
        Defaults to fork on Linux and spawn on macOS. Use spawn in threaded programs.
    renderer
        Share the fonts and layout settings used for individual designs.
    """

    def __init__(
        self,
        workers: int = 1,
        *,
        start_method: Literal["spawn", "fork"] | None = None,
        renderer: Renderer | None = None,
    ) -> None:
        _validate_workers(workers)
        self.failures: dict[int, str] = {}
        self.workers = workers
        self.start_method = start_method
        self.renderer = renderer if renderer is not None else Renderer()

    def render(
        self,
        dataset: DesignDataset,
        output_dir: str | Path,
        *,
        max_size: int | None = None,
        on_error: Literal["raise", "record"] = "raise",
        image_format: Literal["png", "webp"] = "png",
    ) -> int:
        """Write 000000.png, 000001.png, ... and return the number written.

        Each file is replaced atomically. ``image_format="webp"`` writes WebP files at quality 100,
        named 000000.webp and so on.

        Parameters
        ----------
        dataset
            A list of designs or any collection implementing :class:`~gd_renderer.datasets.DesignDataset`.
        output_dir
            Destination directory, created if needed. Existing files with matching names are replaced.
        max_size
            Cap each image's longest side in pixels without enlarging smaller designs.
        on_error
            Raise with the dataset index or record errors by index in self.failures.
        image_format
            Choose ``png`` or ``webp`` for the whole batch.

        Raises
        ------
        ValueError
            If the image format is unsupported or the size limit is invalid.
        """
        validate_max_size(max_size)
        suffix = f".{image_format}"
        if suffix not in IMAGE_FORMATS:
            raise ValueError("image_format must be 'png' or 'webp'")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)

        render = partial(_render_design, dataset, directory, suffix, max_size)
        total = len(dataset)
        self.failures = {}
        _, self.failures = _execute(
            render,
            self.workers,
            total,
            self.renderer,
            on_error=on_error,
            start_method=self.start_method,
        )
        return total - len(self.failures)


def _render_design(dataset, directory, suffix, max_size, renderer, index):
    image = renderer.render(dataset[index], max_size=max_size)
    write_image(directory / f"{index:06d}{suffix}", image)
