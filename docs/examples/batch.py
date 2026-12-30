"""Render four variations, then read them back from disk on demand."""

from pathlib import Path

from gd_renderer import Design, Ellipse, Rectangle, Text
from gd_renderer.rendering import BatchRenderer

records = [
    ("001", "Forest", "#103E36", "#FFD470"),
    ("002", "Coast", "#152C4A", "#FF866E"),
    ("003", "Desert", "#9E402D", "#FFE7BA"),
    ("004", "Mountains", "#382F66", "#C5B5FF"),
]


def make_design(key, title, background, accent):
    elements = [
        Text(
            x=40,
            y=32,
            content=f"FIELD NOTES   /   {key}",
            font_size=20,
            color=accent,
        ),
        Text(x=36, y=92, content=title, font_size=78, weight=700, color="#FFF6E5"),
        Ellipse(x=366, y=192, width=180, height=180, color=accent),
        Rectangle(x=40, y=250, width=508, height=10, color="#FFF6E5"),
    ]
    return Design(600, 400, elements, background=background, id=key)


# Render the records
designs = [make_design(*row) for row in records]
batch = BatchRenderer()
batch.render(designs, "renders")

# Save the designs
folder = Path("designs")
folder.mkdir(exist_ok=True)
for design in designs:
    design.save(folder / f"{design.id}.json")


# Load on demand
class JSONDataset:
    def __init__(self, directory):
        self.paths = sorted(Path(directory).glob("*.json"))

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, index):
        return Design.load(self.paths[index])


# Map the outputs
dataset = JSONDataset(folder)
batch.render(dataset, "previews", max_size=300)
for index, path in enumerate(dataset.paths):
    print(path.name, f"previews/{index:06d}.png")
