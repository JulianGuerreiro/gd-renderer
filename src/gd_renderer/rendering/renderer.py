import logging
from dataclasses import replace
from pathlib import Path
from typing import Literal

import skia  # type: ignore

from ..design import Design
from ..elements import Ellipse, Image, Rectangle, Text, _color
from ..fonts import FontRegistry
from . import layout
from .layout import TextLayoutOptions
from .text import DEFAULT_FAMILIES, coverage_checker, resolve_spans

logger = logging.getLogger(__name__)
_IMAGE_SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)


MissingFonts = Literal["fallback", "warn", "error"]

# Largest output raster, 16384 x 16384 pixels or 1 GiB of RGBA. Larger canvases must be
# rendered with max_size. This limit does not cover decoded input images.
MAX_OUTPUT_PIXELS = 16384 * 16384


class MissingFontError(ValueError):
    """A requested family or required character is unavailable."""


class Renderer:
    """Render a Design at its original size or limit the longest side with max_size.

    Parameters
    ----------
    fonts
        A font file, directory or shared registry. Omit to use system fonts.
    missing_fonts
        Use "warn" to log substitutions, "fallback" for silent substitution or
        "error" to raise MissingFontError for missing families or uncovered characters.
    text_layout
        Use TextLayoutOptions.crello() for height-aware wrapping and Crello spacing.
        By default the renderer wraps words according to the box width.

    Examples
    --------
    >>> from gd_renderer import Design, Text
    >>> from gd_renderer.rendering import Renderer
    >>> design = Design(400, 200).add(Text(content="Hello"))
    >>> preview = Renderer().render(design, max_size=100)
    >>> preview.width(), preview.height()
    (100, 50)
    """

    def __init__(
        self,
        fonts: str | Path | FontRegistry | None = None,
        *,
        missing_fonts: MissingFonts = "warn",
        text_layout: TextLayoutOptions | None = None,
    ) -> None:
        if missing_fonts not in ("warn", "fallback", "error"):
            raise ValueError("missing_fonts must be 'fallback', 'warn' or 'error'")
        self.missing_fonts = missing_fonts
        if text_layout is not None and not isinstance(text_layout, TextLayoutOptions):
            raise TypeError("text_layout must be a TextLayoutOptions instance")
        self.text_layout = text_layout if text_layout is not None else TextLayoutOptions()
        self._unresolved_fonts: set[str] = set()
        # Font lookups are cached for the renderer's lifetime and rebuilt when its fonts change.
        self._font_collection: skia.textlayout.FontCollection | None = None
        self._unicode: skia.Unicode | None = None
        self._default_families = DEFAULT_FAMILIES
        self._registry_version: int | None = None
        if isinstance(fonts, (str, Path)):
            fonts = FontRegistry._from_path(fonts)
        elif fonts is not None and not isinstance(fonts, FontRegistry):
            raise TypeError("fonts must be a font file, directory or FontRegistry")
        self._registry = fonts
        self.font_manager = skia.FontMgr()
        self._missing_chars = coverage_checker(self.font_manager)
        self._unresolved_glyphs: set[str] = set()
        self._sync_registry()
        # Fontconfig can substitute unrelated families, so check installed names directly.
        if self._registry_version is None:
            self._families = {name.casefold() for name in self.font_manager}
            self._resolve_family = lambda name: name.strip().casefold()

    def _sync_registry(self):
        registry = self._registry
        if not registry or not registry._names or registry._version == self._registry_version:
            return
        self._registry_version = registry._version
        self._font_collection = None
        self.font_manager = registry._provider
        self._missing_chars = coverage_checker(self.font_manager)
        self._unresolved_glyphs.clear()
        self._families = registry._names.keys()
        self._resolve_family = registry._key
        self._default_families = tuple(registry._key(name) for name in DEFAULT_FAMILIES)
        self._unresolved_fonts.difference_update(self._families)

    def _layout_text(
        self, element: Text, identifier=None, *, missing: set[str] | None = None, glyphs=None
    ):
        """Resolve fonts once for both painting and optional diagnostics."""
        self._sync_registry()

        def resolve(requested: str) -> str:
            if not requested.strip():
                return ""
            family = self._resolve_family(requested)
            if family in self._families:
                return family
            if missing is not None:
                missing.add(requested)
            first = family not in self._unresolved_fonts
            self._unresolved_fonts.add(family)
            if self.missing_fonts == "error":
                raise MissingFontError(
                    f"Missing font family {requested!r} in element {identifier!r}"
                )
            if first and self.missing_fonts == "warn":
                logger.warning(
                    "Missing font family %r in element %r. Allowing fallback.",
                    requested,
                    identifier,
                )
            return self._registry._fallback(family) if self._registry else family

        if self._font_collection is None:
            self._font_collection = layout.make_font_collection(self.font_manager)
        if self._unicode is None:
            self._unicode = skia.Unicode.ICU_Make()
        spans = resolve_spans(element, resolve, self._default_families)
        uncovered = self._missing_chars(spans)
        if uncovered:
            if glyphs is not None:
                glyphs.update(uncovered)
            new = uncovered - self._unresolved_glyphs
            self._unresolved_glyphs.update(uncovered)
            if self.missing_fonts == "error" or (new and self.missing_fonts == "warn"):
                codes = ", ".join(f"U+{ord(c):04X}" for c in sorted(uncovered))
                message = f"Missing glyphs {codes} in element {identifier!r}"
                if self.missing_fonts == "error":
                    raise MissingFontError(message)
                logger.warning(message)
        return layout.layout_text(
            element,
            spans,
            self._font_collection,
            self._unicode,
            options=self.text_layout,
        )

    def _prepare_text(self, element, identifier, missing=None, glyphs=None):
        lines = self._layout_text(element, identifier, missing=missing, glyphs=glyphs)
        if element.width is None or element.height is None:
            lines = list(lines)
            # Empty strings have no paragraph. Keep a positive, serializable box.
            width = lines[0][3].natural_width if lines else 1.0
            height = (
                sum(p.Height for p, *_ in lines)
                if lines
                else element.font_size * element.line_spacing
            )
            element = replace(
                element, width=element.width or width, height=element.height or max(height, 1.0)
            )
        return element, lines

    def resolve(self, design: Design) -> Design:
        """Return a design with automatic dimensions fixed using this renderer's fonts.

        Text boxes follow the paragraph layout, including line spacing and explicit
        breaks. Empty text reserves one line with a minimum width of one pixel.
        Images preserve their original aspect ratio when one side is supplied.
        """
        if not isinstance(design, Design):
            raise TypeError("Renderer.resolve expects a Design.")
        elements = []
        for i, element in enumerate(design.elements):
            if isinstance(element, Image):
                element = element._sized()
            elif isinstance(element, Text) and (element.width is None or element.height is None):
                element, _ = self._prepare_text(element, element.id or i)
            elements.append(element)
        return design.with_changes(elements=elements)

    def _paint_elements(self, canvas, elements, render_text=True, *, paragraphs=None):
        for index, element in elements:
            angle, opacity, identifier = element.angle, element.opacity, element.id or index
            if opacity == 0 or (isinstance(element, Text) and not render_text):
                continue
            if isinstance(element, Image):
                element = element._sized()
            elif isinstance(element, Text) and paragraphs is None:
                element, lines = self._prepare_text(element, identifier)
            x, y, width, height = element.x, element.y, element.width, element.height
            assert width is not None and height is not None
            with skia.AutoCanvasRestore(canvas):
                canvas.translate(x, y)
                if angle:
                    canvas.rotate(angle, width / 2, height / 2)
                if isinstance(element, (Rectangle, Ellipse)):
                    rect = skia.Rect.MakeWH(width, height)
                    color = _color(element.color)
                    paint = skia.Paint(Color=color, AntiAlias=True)
                    paint.setAlphaf(paint.getAlphaf() * opacity)
                    if isinstance(element, Ellipse):
                        canvas.drawOval(rect, paint)
                    else:
                        radius = element.radius
                        canvas.drawRoundRect(rect, radius, radius, paint)
                elif isinstance(element, Text):
                    # Composite overlapping glyphs as one layer. AutoCanvasRestore
                    # restores the saved layer at the end of this element.
                    if opacity < 1:
                        canvas.saveLayerAlpha(None, round(255 * opacity))
                    if paragraphs is not None:
                        # Measurement paints the same layout locally and in canvas coordinates.
                        for paragraph, px, py in paragraphs[index]:
                            paragraph.paint(canvas, px, py)
                        continue
                    for paragraph, px, py, _ in lines:
                        paragraph.paint(canvas, px, py)
                else:
                    image = element.image
                    dst = skia.Rect.MakeWH(width, height)
                    paint = skia.Paint(AntiAlias=True)
                    paint.setAlphaf(opacity)
                    canvas.drawImageRect(image, dst, _IMAGE_SAMPLING, paint)

    @property
    def unresolved_glyphs(self) -> frozenset[str]:
        """Characters without font coverage since the last registry update."""
        self._sync_registry()
        return frozenset(self._unresolved_glyphs)

    @property
    def unresolved_fonts(self) -> frozenset[str]:
        """Normalized missing family names encountered by this renderer."""
        return frozenset(self._unresolved_fonts)

    def render(
        self, design: Design, *, max_size: int | None = None, render_text: bool = True
    ) -> skia.Image:
        """Render the elements in paint order.

        Parameters
        ----------
        design
            Canvas and typed elements to draw.
        max_size
            Longest output side in pixels. Smaller designs retain their dimensions.
        render_text
            Whether to paint text elements.

        Returns
        -------
        skia.Image
            CPU raster snapshot of the canvas.

        Raises
        ------
        MissingFontError
            If a family or character is unavailable and ``missing_fonts="error"``.
        ValueError
            If ``max_size`` is supplied and is not a positive integer.
        """
        if not isinstance(design, Design):
            raise TypeError("Renderer.render expects a Design.")
        validate_max_size(max_size)
        background = (
            skia.ColorTRANSPARENT if design.background is None else _color(design.background)
        )
        self._sync_registry()
        scale, size = _get_scale_size(design.width, design.height, max_size)
        if size[0] * size[1] > MAX_OUTPUT_PIXELS:
            raise ValueError(
                f"Output of {size[0]}x{size[1]} pixels exceeds the limit. Pass a smaller max_size."
            )
        try:
            surface = skia.Surface(size[0], size[1])
        except TypeError as exc:
            # skia-python reports a failed allocation as a TypeError from its factory.
            raise MemoryError(f"Could not allocate a {size[0]}x{size[1]} canvas") from exc
        with surface as canvas:
            canvas.scale(scale[0], scale[1])
            canvas.clear(background)
            self._paint_elements(canvas, enumerate(design.elements), render_text)
        return surface.makeImageSnapshot()


def validate_max_size(max_size: int | None) -> None:
    if max_size is not None and (type(max_size) is not int or max_size <= 0):
        raise ValueError("max_size must be a positive integer")


def _get_scale_size(
    width: float, height: float, max_size: int | None = None
) -> tuple[tuple[float, float], tuple[int, int]]:
    """Fit the canvas within max_size while keeping each axis at least one pixel."""
    scale = 1.0 if max_size is None else min(1.0, max_size / max(width, height))
    w, h = round(width * scale), round(height * scale)
    # Preserve the uniform drawing scale unless an axis would disappear.
    sx = scale if w else 1.0 / width
    sy = scale if h else 1.0 / height
    return (sx, sy), (max(1, w), max(1, h))
