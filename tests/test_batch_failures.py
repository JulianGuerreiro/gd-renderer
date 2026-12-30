import csv
import json

import pytest

from gd_renderer import Design
from gd_renderer.measure import measure_dataset
from gd_renderer.rendering import BatchRenderer


class Broken:
    def __len__(self):
        return 3

    def __getitem__(self, i):
        if i == 1:
            raise ValueError("bad row")
        return Design(4, 4, [], id=str(i))


@pytest.mark.parametrize("workers", [1, 2])
def test_failed_indices(tmp_path, workers):
    batch = BatchRenderer(workers)
    with pytest.raises(ValueError, match="bad row") as err:
        batch.render(Broken(), tmp_path)
    assert "Dataset index 1" in err.value.__notes__
    assert batch.render(Broken(), tmp_path, on_error="record") == 2
    assert not (tmp_path / "000001.png").exists()
    result = measure_dataset(Broken(), workers=workers, on_error="record")
    assert result.indices == (0, 2)
    assert result.failures == batch.failures == {1: "ValueError: bad row"}
    assert result.summary()["failed_designs"] == 1
    result.to_csv(tmp_path / "rows.csv")
    result.to_json(tmp_path / "rows.json")
    assert json.loads((tmp_path / "rows.json").read_text())["indices"] == [0, 2]
    assert [
        r["index"] for r in csv.DictReader((tmp_path / "rows.csv").read_text().splitlines())
    ] == ["0", "2"]


def test_explicit_spawn(tmp_path):
    data = [Design(5, 5, [])] * 2
    batch = BatchRenderer(2, start_method="spawn")
    assert batch.render(data, tmp_path) == 2
    assert measure_dataset(data, workers=2, start_method="spawn") == measure_dataset(data)
    with pytest.raises(ValueError, match="start_method"):
        measure_dataset(data, start_method="invalid")
