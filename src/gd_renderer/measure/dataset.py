"""Ordered dataset measurements and portable exports."""

import csv
import json
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Literal

from ..datasets import DesignDataset
from ..rendering import Renderer
from ..rendering.renderer import validate_max_size
from ..utils.executor import _execute
from .design import measure_design
from .results import DesignMetrics, mean


@dataclass(frozen=True)
class DatasetMetrics:
    """Measurements and summary statistics for a dataset."""

    reports: tuple[DesignMetrics, ...]

    failures: dict[int, str] = field(default_factory=dict)

    @property
    def indices(self) -> tuple[int, ...]:
        """Original dataset index for each successful report."""
        return tuple(
            i for i in range(len(self.reports) + len(self.failures)) if i not in self.failures
        )

    def summary(self) -> dict[str, float | None]:
        """Macro-average each available metric across designs."""
        rows = [r.summary() for r in self.reports]

        painted = [row for row in rows if row["text_ink_overflow_rate"] is not None]
        availability = {}
        if rows:
            availability["designs_with_text_ink"] = len(painted)
            for name in ("text_horizontal_word_overflow", "text_vertical_line_overflow"):
                availability[name + "_available_designs"] = sum(
                    row[name + "_rate"] is not None for row in painted
                )

        def average(key):
            # A missing directional check on painted text can hide a failure.
            if key in ("text_horizontal_word_overflow_rate", "text_vertical_line_overflow_rate"):
                if any(
                    row[key] is None and row["text_ink_overflow_rate"] is not None for row in rows
                ):
                    return None
            return mean(row[key] for row in rows if row[key] is not None)

        return {
            "designs": len(rows),
            **availability,
            **({"failed_designs": len(self.failures)} if self.failures else {}),
            **{k: average(k) for k in (rows[0] if rows else [])},
        }

    def to_json(self, path: str | Path) -> None:
        """Write the summary and ordered design reports as JSON."""
        with Path(path).open("w", encoding="utf-8") as stream:
            stream.write('{"summary":')
            json.dump(self.summary(), stream, allow_nan=False)
            stream.write(',"reports":[')
            for i, report in enumerate(self.reports):
                if i:
                    stream.write(",")
                json.dump(report.to_dict(), stream, allow_nan=False)
            stream.write("]")
            if self.failures:
                stream.write(',"indices":')
                json.dump(self.indices, stream)
                stream.write(',"failures":')
                json.dump(self.failures, stream)
            stream.write("}")

    def to_csv(self, path: str | Path) -> None:
        """Write one flat summary row per design."""
        with Path(path).open("w", newline="", encoding="utf-8") as stream:
            keys = list(self.reports[0].summary()) if self.reports else []
            writer = csv.DictWriter(stream, fieldnames=["index", "id", *keys])
            writer.writeheader()
            for i, report in zip(self.indices, self.reports, strict=True):
                writer.writerow(dict(index=i, id=report.id, **report.summary()))


def _measure(dataset, max_size, renderer, index):
    return measure_design(dataset[index], renderer=renderer, max_size=max_size)


def measure_dataset(
    dataset: DesignDataset,
    *,
    renderer: Renderer | None = None,
    start_method: Literal["spawn", "fork"] | None = None,
    workers: int = 1,
    on_error: Literal["raise", "record"] = "raise",
    max_size: int | None = None,
) -> DatasetMetrics:
    """Measure an indexable collection in dataset order.

    Parameters
    ----------
    dataset
        Sized collection of designs with integer indexing.
    renderer
        Supplies registered fonts and layout options.
    on_error
        Raise with the dataset index or record errors in failures and summarize successful reports.
    start_method
        Defaults to fork on Linux and spawn on macOS. Use spawn in threaded programs.
    workers
        Worker count.
    max_size
        Limit the longest raster side in pixels.

    Returns
    -------
    DatasetMetrics
        Ordered reports with summary and export methods.
    """
    validate_max_size(max_size)
    renderer = renderer or Renderer()

    measure = partial(_measure, dataset, max_size)

    return DatasetMetrics(
        *_execute(
            measure,
            workers,
            len(dataset),
            renderer,
            collect=True,
            on_error=on_error,
            start_method=start_method,
        )
    )
