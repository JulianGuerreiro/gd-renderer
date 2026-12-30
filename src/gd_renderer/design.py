"""The portable design document."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .elements import Ellipse, Image, Rectangle, Text, _color, _normalize, _optional_string


@dataclass(frozen=True)
class Design:
    """A canvas with an ordered sequence of elements.

    Edits return a new design. Keep the original to compare versions or reuse it as a template.

    Parameters
    ----------
    width, height
        Positive integer canvas dimensions in pixels.
    elements
        Elements ordered from back to front. Defaults to an empty canvas. Coordinates start at the top left.
    id
        Optional identifier carried through serialization.
    background
        Hex color in RGB or RGBA order. Use ``None`` for a transparent canvas.

    Examples
    --------
    >>> from gd_renderer import Design, Text
    >>> original = Design(400, 200)
    >>> greeting = original.add(Text(content="Hello"))
    >>> len(original.elements), len(greeting.elements)
    (0, 1)
    """

    width: int
    height: int
    elements: Sequence[Text | Image | Rectangle | Ellipse] = ()
    id: str | None = None
    background: str | None = "#FFFFFF"

    def __post_init__(self) -> None:
        if self.background is not None:
            _color(self.background)
        _optional_string("id", self.id)
        for name in ("width", "height"):
            value = _normalize(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(
                    f"Canvas dimensions must be positive integers, got {name}={value!r}"
                )
        elements = tuple(self.elements)
        if not all(isinstance(element, (Text, Image, Rectangle, Ellipse)) for element in elements):
            raise TypeError("Design expects typed elements.")
        object.__setattr__(self, "elements", elements)

    def with_changes(self, **changes: Any) -> "Design":
        """Return a new design with the specified constructor fields changed."""
        return replace(self, **changes)

    def add(self, *elements: Text | Image | Rectangle | Ellipse) -> "Design":
        """Return a new design with elements added on top in the given order."""
        return self.with_changes(elements=(*self.elements, *elements))

    def update_element(self, index: int, **changes: Any) -> "Design":
        """Return a new design with the specified fields changed on one element.

        Index 0 selects the backmost element and -1 selects the frontmost element.
        An out-of-range index raises IndexError.
        """
        elements = list(self.elements)
        elements[index] = replace(elements[index], **changes)
        return self.with_changes(elements=elements)

    def remove(self, index: int) -> "Design":
        """Return a new design without the element at index (0 is back, -1 is front).

        An out-of-range index raises IndexError.
        """
        elements = list(self.elements)
        del elements[index]
        return self.with_changes(elements=elements)

    def to_dict(self) -> dict[str, Any]:
        """Return an independent JSON-compatible document with embedded images."""
        from .io.serialization import to_dict

        return to_dict(self)

    def to_json(self) -> str:
        """Serialize a self-contained document with embedded PNG data."""
        from .io.serialization import to_json

        return to_json(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Design":
        """Read a document without changing the caller's dictionary."""
        from .io.serialization import from_dict

        return from_dict(data)

    @classmethod
    def from_json(cls, payload: str) -> "Design":
        """Read a JSON string without accessing external image files."""
        from .io.serialization import from_json

        return from_json(payload)

    def save(self, path: str | Path, *, assets_dir: str | Path | None = None) -> None:
        """Write JSON with embedded PNGs or assets relative to the document."""
        from .io.serialization import save

        save(self, Path(path), assets_dir)

    @classmethod
    def load(cls, path: str | Path) -> "Design":
        """Read a JSON design and resolve its local images."""
        from .io.serialization import load

        return load(Path(path))
