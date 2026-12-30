"""Dataset-independent elements. Coordinates and sizes are in canvas pixels."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from typing import Any

import numpy as np
import skia


def _normalize(obj, name: str) -> Any:
    """Store JSON-compatible Python values for NumPy numeric and boolean fields."""
    value = getattr(obj, name)
    if isinstance(value, np.generic) and value.dtype.kind in "iufb":
        value = float(value) if value.dtype.kind == "f" else value.item()
        object.__setattr__(obj, name, value)
    return value


def _number(obj, name: str, *, positive=False) -> None:
    value = _normalize(obj, name)
    if value is not None and type(value) not in (int, float):
        raise TypeError(f"{name} must be a number")
    if value is None or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")


def _optional_string(name: str, value: str | None) -> None:
    if value is not None and not isinstance(value, str):
        raise TypeError(f"{name} must be a string or None")


def _check_style(style: "Span | Text") -> None:
    """A span can inherit any field. A text element supplies the defaults."""
    required = isinstance(style, Text)
    if (required or style.font_family is not None) and not isinstance(style.font_family, str):
        raise TypeError("font_family must be a string")
    if required or style.italic is not None:
        if type(_normalize(style, "italic")) is not bool:
            raise TypeError("italic must be a boolean")
    if required or style.font_size is not None:
        _number(style, "font_size", positive=True)
    if required or style.letter_spacing is not None:
        _number(style, "letter_spacing")
    if required or style.weight is not None:
        weight = _normalize(style, "weight")
        if type(weight) is not int or not 1 <= weight <= 1000:
            raise ValueError("weight must be an integer between 1 and 1000")
    if required or style.color is not None:
        _color(style.color)


def _color(value: str | None) -> int:
    if not isinstance(value, str):
        raise TypeError("color must be a string in #RRGGBB or #RRGGBBAA format")
    return _parse_color(value)


# Validation and painting frequently use the same small palette.
@lru_cache(maxsize=256)
def _parse_color(value: str) -> int:
    if (
        len(value) not in (7, 9)
        or value[0] != "#"
        or any(c not in "0123456789abcdefABCDEF" for c in value[1:])
    ):
        raise ValueError("Color must be #RRGGBB or #RRGGBBAA")
    alpha = int(value[7:], 16) if len(value) == 9 else 255
    return (alpha << 24) | int(value[1:7], 16)


@dataclass(frozen=True, kw_only=True)
class _Element:
    """Rotate clockwise in degrees around the center of the box."""

    width: float | None
    height: float | None
    x: float = 0
    y: float = 0
    angle: float = 0
    opacity: float = 1
    id: str | None = None

    def __post_init__(self) -> None:
        _optional_string("id", self.id)
        for name in ("x", "y", "angle", "opacity"):
            _number(self, name)
        auto = isinstance(self, (Text, Image))
        for name in ("width", "height"):
            if not auto or getattr(self, name) is not None:
                _number(self, name, positive=True)
        if not 0 <= self.opacity <= 1:
            raise ValueError("Element opacity must be between 0 and 1")


@dataclass(frozen=True)
class Span:
    """Style part of a sentence without splitting it into separate elements.

    Each omitted style inherits from the enclosing :class:`Text`. Include spaces between words in the content.

    Parameters
    ----------
    content
        Characters to draw in this style.
    font_family
        Family name. An empty string uses the default font list.
    font_size
        Positive size in design pixels.
    color
        Text color in ``#RRGGBB`` or ``#RRGGBBAA`` format.
    weight
        Integer from 1 to 1000. Regular is 400 and bold is 700.
    italic
        Request an italic face.
    letter_spacing
        Extra space between characters in pixels. Negative values tighten the text.

    Examples
    --------
    >>> from gd_renderer import Span
    >>> from gd_renderer import Text
    >>> title = Text(content=[Span("Save "), Span("20%", weight=700)])
    >>> title.text
    'Save 20%'
    """

    content: str
    font_family: str | None = None
    font_size: float | None = None
    color: str | None = None
    weight: int | None = None
    italic: bool | None = None
    letter_spacing: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.content, str):
            raise TypeError("Span content must be a string")
        _check_style(self)


@dataclass(frozen=True, kw_only=True)
class Text(_Element):
    """Lay out a string or styled spans in one box.

    The box guides wrapping without clipping ink. Use :meth:`~gd_renderer.rendering.Renderer.resolve` to inspect automatic dimensions.

    Parameters
    ----------
    content
        Plain text or a sequence of :class:`Span` objects. Newlines start new lines.
    width
        Wrapping width in pixels. Omit to keep only explicit breaks.
    height
        Box height in pixels. Omit to fit the laid-out lines.
    x
        Left edge before rotation, in pixels from the left of the canvas.
    y
        Top edge before rotation, in pixels from the top of the canvas.
    angle
        Clockwise rotation in degrees around the center of the box.
    opacity
        Element opacity from 0 (transparent) to 1 (opaque).
    id
        Optional identifier preserved in the design file.
    font_family
        Family name. An empty string uses the default font list.
    font_size
        Positive size in design pixels.
    color
        Text color in ``#RRGGBB`` or ``#RRGGBBAA`` format.
    weight
        Integer from 1 to 1000. Regular is 400 and bold is 700.
    italic
        Request an italic face.
    letter_spacing
        Extra space between characters in pixels. Negative values tighten the text.
    line_spacing
        Positive multiplier of font size. At 20 pixels, 1.2 requests a 24-pixel line height.
    align
        Horizontal alignment within the box. Choose left, center, right or justify.
    line_indices
        One nonnegative integer per character, including newlines. See :doc:`/reference/rendering` to enable stored breaks.

    Examples
    --------
    >>> from gd_renderer import Text
    >>> title = Text(content="New arrivals", width=240, font_size=32, align="center")
    """

    width: float | None = None
    height: float | None = None
    content: str | Sequence[Span]
    font_family: str = ""
    font_size: float = 16
    color: str = "#000000"
    weight: int = 400
    italic: bool = False
    letter_spacing: float = 0
    line_spacing: float = 1
    align: str = "left"
    line_indices: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_style(self)
        alignments = ("left", "center", "right", "justify")
        if not isinstance(self.align, str) or self.align not in alignments:
            raise ValueError("align must be left, center, right or justify")
        _number(self, "line_spacing", positive=True)
        if self.line_indices is not None:
            labels = tuple(i.item() if isinstance(i, np.integer) else i for i in self.line_indices)
            object.__setattr__(self, "line_indices", labels)
        if not isinstance(self.content, str):
            object.__setattr__(self, "content", tuple(self.content))
            if not all(isinstance(run, Span) for run in self.content):
                raise TypeError("Text content must be a string or sequence of spans")

    @property
    def text(self) -> str:
        """Plain text independent of style boundaries."""
        if isinstance(self.content, str):
            return self.content
        return "".join(run.content for run in self.content)


@dataclass(frozen=True, kw_only=True)
class Image(_Element):
    """Place an image on the canvas. Omit both dimensions to keep its original pixel size.

    Parameters
    ----------
    image
        A ``skia.Image``. Images with a different color profile are converted to sRGB.
    width
        Width in pixels. Set only this side to scale height proportionally.
    height
        Height in pixels. Set both dimensions to stretch the image to the box.
    x
        Left edge before rotation, in pixels from the left of the canvas.
    y
        Top edge before rotation, in pixels from the top of the canvas.
    angle
        Clockwise rotation in degrees around the center of the box.
    opacity
        Element opacity from 0 (transparent) to 1 (opaque).
    id
        Optional identifier preserved in the design file.
    source_type
        Optional label for the original element type in an imported design.

    Examples
    --------
    >>> from gd_renderer import Image
    >>> import skia
    >>> pixels = skia.Surface(640, 480).makeImageSnapshot()
    >>> thumbnail = Image(image=pixels, width=160)
    """

    width: float | None = None
    height: float | None = None

    image: skia.Image
    source_type: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        _optional_string("source_type", self.source_type)
        if not isinstance(self.image, skia.Image):
            raise TypeError("Expected a Skia image")
        info = self.image.imageInfo()
        space = info.colorSpace()
        if space is not None and not space.isSRGB():
            info = info.makeColorSpace(skia.ColorSpace.MakeSRGB())
        # Filtering straight alpha would blend hidden RGB into visible edges.
        if info.alphaType() == skia.kUnpremul_AlphaType:
            info = info.makeAlphaType(skia.kPremul_AlphaType)
        if info != self.image.imageInfo():
            bitmap = skia.Bitmap()
            bitmap.allocPixels(info)
            if not self.image.readPixels(bitmap.pixmap(), 0, 0):
                raise ValueError("Cannot convert image pixels")
            bitmap.setImmutable()
            object.__setattr__(self, "image", skia.Image.MakeFromBitmap(bitmap))

    def __reduce__(self):
        from .utils.spawn import reduce_element

        image = self.image
        return reduce_element(self, image)

    def _sized(self) -> "Image":
        if self.width is not None and self.height is not None:
            return self
        w, h = self.image.width(), self.image.height()
        if self.width is not None:
            return replace(self, height=self.width * h / w)
        if self.height is not None:
            return replace(self, width=self.height * w / h)
        return replace(self, width=w, height=h)


@dataclass(frozen=True, kw_only=True)
class Rectangle(_Element):
    """Draw a filled rectangle with square or rounded corners.

    Parameters
    ----------
    width
        Positive box width in pixels.
    height
        Positive box height in pixels.
    x
        Left edge before rotation, in pixels from the left of the canvas.
    y
        Top edge before rotation, in pixels from the top of the canvas.
    angle
        Clockwise rotation in degrees around the center of the box.
    opacity
        Element opacity from 0 (transparent) to 1 (opaque).
    id
        Optional identifier preserved in the design file.
    color
        Fill in ``#RRGGBB`` or ``#RRGGBBAA`` format.
    radius
        Corner radius in pixels. Zero keeps corners square.

    Examples
    --------
    >>> from gd_renderer import Rectangle
    >>> card = Rectangle(width=320, height=180, radius=12, color="#184864")
    """

    width: float
    height: float
    color: str = "#000000"
    radius: float = 0

    def __post_init__(self) -> None:
        super().__post_init__()
        _color(self.color)
        _number(self, "radius")
        if self.radius < 0:
            raise ValueError("Corner radius must be nonnegative")


@dataclass(frozen=True, kw_only=True)
class Ellipse(_Element):
    """Draw an ellipse touching all four sides of its box. Use equal dimensions for a circle.

    Parameters
    ----------
    width
        Positive box width in pixels.
    height
        Positive box height in pixels.
    x
        Left edge before rotation, in pixels from the left of the canvas.
    y
        Top edge before rotation, in pixels from the top of the canvas.
    angle
        Clockwise rotation in degrees around the center of the box.
    opacity
        Element opacity from 0 (transparent) to 1 (opaque).
    id
        Optional identifier preserved in the design file.
    color
        Fill in ``#RRGGBB`` or ``#RRGGBBAA`` format.

    Examples
    --------
    >>> from gd_renderer import Ellipse
    >>> dot = Ellipse(x=12, y=12, width=24, height=24, color="#EB664C")
    """

    width: float
    height: float
    color: str = "#000000"

    def __post_init__(self) -> None:
        super().__post_init__()
        _color(self.color)
