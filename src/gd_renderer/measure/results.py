"""Measurement values. Distances are in design pixels and ratios are unitless."""

from dataclasses import asdict, dataclass
from statistics import fmean


def mean(values):
    values = list(values)
    return fmean(values) if values else None


@dataclass(frozen=True)
class Sides:
    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class Bounds(Sides):
    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top


@dataclass(frozen=True)
class TextMetrics:
    """Measurements of a text element before rotation, clipping and occlusion."""

    bbox_width: float
    bbox_height: float
    line_count: int
    intrinsic_width: float
    missing_fonts: tuple[str, ...]
    ink_bbox: Bounds | None
    ink_coverage: float
    ink_overflow: float | None
    line_breaks: tuple[int, ...] | None
    overflowing_words: tuple[tuple[int, int], ...] | None
    horizontal_word_overflow: bool | None
    last_line_ink_overflow: float | None
    vertical_line_overflow: bool | None
    missing_glyphs: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        """Return text measurements as a dictionary, including nested bounds."""
        return asdict(self)


@dataclass(frozen=True)
class Occlusion:
    visible_ratio: float
    occluders: dict[int, float]
    by_text: float
    by_images: float
    by_shapes: float

    @property
    def ratio(self) -> float:
        return 1 - self.visible_ratio

    @property
    def fully_occluded(self) -> bool:
        return self.visible_ratio == 0


@dataclass(frozen=True)
class ElementMetrics:
    """Box, ink and visibility measurements for one element."""

    index: int
    id: str | None
    kind: str
    bbox_canvas_overflow: float
    bbox_margins: Sides
    text: TextMetrics | None
    ink_coverage: float = 0.0
    ink_canvas_overflow: float | None = None
    ink_occlusion: Occlusion | None = None
    is_invisible: bool | None = None


@dataclass(frozen=True)
class Overlap:
    first: int
    second: int
    area: float
    iou: float
    iomin: float


@dataclass(frozen=True)
class FlagSummary:
    """Counts of painted elements. Incomplete checks have no affected count or rate."""

    count: int
    affected: int | None

    @property
    def rate(self) -> float | None:
        return self.affected / self.count if self.count and self.affected is not None else None


def flags(values):
    values = list(values)
    return FlagSummary(len(values), None if None in values else sum(values))


@dataclass(frozen=True)
class Distribution:
    count: int
    affected: int
    rate: float | None
    mean: float | None


def distribution(values):
    values = [v for v in values if v is not None]
    n = len(values)
    affected = sum(v > 0 for v in values)
    return Distribution(n, affected, affected / n if n else None, mean(values))


@dataclass(frozen=True)
class OcclusionSummary(Distribution):
    by_text: float | None
    by_images: float | None
    by_shapes: float | None


@dataclass(frozen=True)
class CanvasOverflow:
    text: Distribution
    images: Distribution
    shapes: Distribution


@dataclass(frozen=True)
class DesignMetrics:
    """Element metrics and pairwise intersections in paint order."""

    id: str | None
    elements: tuple[ElementMetrics, ...]
    bbox_overlap: tuple[Overlap, ...]
    ink_overlap: tuple[Overlap, ...]

    def overlaps(self, first: str, second: str, *, source: str = "ink") -> tuple[Overlap, ...]:
        """Select a pair of element kinds in either order, preserving paint order.

        Parameters
        ----------
        first, second
            Choose ``text``, ``image`` or ``shape`` for each element. Repeat a kind to compare elements of the same type.
        source
            Use ``ink`` for shared painted pixels on the canvas or ``bbox`` for intersecting allocation rectangles before clipping.

        Raises
        ------
        ValueError
            If either kind or the source is unknown.
        """
        kinds = {first, second}
        if not kinds <= {"text", "image", "shape"}:
            raise ValueError("Expected text, image or shape")
        if source not in ("ink", "bbox"):
            raise ValueError("Expected ink or bbox")
        pairs = self.ink_overlap if source == "ink" else self.bbox_overlap
        return tuple(
            p for p in pairs if {self.elements[p.first].kind, self.elements[p.second].kind} == kinds
        )

    @property
    def text_ink_overflow(self) -> Distribution:
        """Fraction of each text mask outside its allocation, excluding empty masks."""
        return distribution(e.text.ink_overflow for e in self.elements if e.text)

    @property
    def text_horizontal_word_overflow(self) -> FlagSummary:
        """Painted text elements with at least one whole word outside horizontally."""
        return flags(
            e.text.horizontal_word_overflow for e in self.elements if e.text and e.text.ink_bbox
        )

    @property
    def text_vertical_line_overflow(self) -> FlagSummary:
        """Painted text elements with more than 20% of a multiline final line outside vertically."""
        return flags(
            e.text.vertical_line_overflow for e in self.elements if e.text and e.text.ink_bbox
        )

    def _canvas(self, field):
        return CanvasOverflow(
            *(
                distribution(getattr(e, field) for e in self.elements if e.kind == k)
                for k in ("text", "image", "shape")
            )
        )

    @property
    def bbox_canvas_overflow(self) -> CanvasOverflow:
        """Share of each rotated box outside the canvas, grouped by element kind."""
        return self._canvas("bbox_canvas_overflow")

    @property
    def ink_canvas_overflow(self) -> CanvasOverflow:
        """Share of each painted mask outside the canvas, grouped by element kind."""
        return self._canvas("ink_canvas_overflow")

    @property
    def ink_occlusion(self) -> Distribution:
        """Fraction hidden by later elements among elements with on-canvas ink."""
        return distribution(e.ink_occlusion.ratio for e in self.elements if e.ink_occlusion)

    @property
    def text_ink_occlusion(self) -> OcclusionSummary:
        """Hidden text fractions and mean contributions by covering element kind."""
        covers = [e.ink_occlusion for e in self.elements if e.text and e.ink_occlusion]
        return OcclusionSummary(
            **vars(distribution(c.ratio for c in covers)),
            by_text=mean(c.by_text for c in covers),
            by_images=mean(c.by_images for c in covers),
            by_shapes=mean(c.by_shapes for c in covers),
        )

    def summary(self) -> dict[str, float | None]:
        """Flat design-level values for tabulation."""
        texts = [e.text for e in self.elements if e.text]
        overflow = self.text_ink_overflow
        occlusion = self.text_ink_occlusion

        row = {
            "elements": len(self.elements),
            "texts": len(texts),
            "text_ink_overflow_rate": overflow.rate,
            "text_ink_overflow_mean": overflow.mean,
            "text_horizontal_word_overflow_rate": self.text_horizontal_word_overflow.rate,
            "text_vertical_line_overflow_rate": self.text_vertical_line_overflow.rate,
            "text_ink_coverage": mean(t.ink_coverage for t in texts),
            "bbox_overlap_pairs": len(self.bbox_overlap),
            "ink_overlap_pairs": len(self.ink_overlap),
            "text_ink_overlap_pairs": len(self.overlaps("text", "text")),
            "text_ink_occlusion": occlusion.mean,
            "ink_occlusion": self.ink_occlusion.mean,
            "fully_occluded_rate": mean(
                e.ink_occlusion.fully_occluded for e in self.elements if e.ink_occlusion
            ),
            "invisible_rate": mean(
                e.is_invisible for e in self.elements if e.is_invisible is not None
            ),
            "missing_glyph_rate": mean(bool(t.missing_glyphs) for t in texts),
            "missing_font_rate": mean(bool(t.missing_fonts) for t in texts),
        }
        for group in ("by_text", "by_images", "by_shapes"):
            row["text_ink_occlusion_" + group] = getattr(occlusion, group)
        for prefix, groups in [
            ("bbox", self.bbox_canvas_overflow),
            ("ink", self.ink_canvas_overflow),
        ]:
            for kind in ("text", "images", "shapes"):
                row[f"{kind}_{prefix}_canvas_overflow_rate"] = getattr(groups, kind).rate
        return row

    def to_dict(self) -> dict:
        """Return element details, overlap pairs and the design summary."""
        data = asdict(self)
        for item, element in zip(data["elements"], self.elements, strict=True):
            if element.ink_occlusion:
                item["ink_occlusion"].update(
                    ratio=element.ink_occlusion.ratio,
                    fully_occluded=element.ink_occlusion.fully_occluded,
                )
        return {**data, "summary": self.summary()}
