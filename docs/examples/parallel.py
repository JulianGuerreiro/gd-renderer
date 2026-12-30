from pathlib import Path

from gd_renderer import Design
from gd_renderer.rendering import BatchRenderer


class JSONDataset:
    def __init__(self, directory):
        self.paths = sorted(Path(directory).glob("*.json"))

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, index):
        return Design.load(self.paths[index])


if __name__ == "__main__":
    dataset = JSONDataset("designs")
    BatchRenderer(workers=4).render(dataset, "parallel")
