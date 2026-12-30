"""Load the Crello dataset and convert its rows into typed designs.

`datasets.load_dataset` can silently fall back to an older local snapshot whose fields
convert to nothing and whose canvas sizes are ClassLabel indices. The loading helpers
therefore pin the snapshot by commit sha, check its features and decode the canvas size
either way.
"""

from __future__ import annotations

import math
import re
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache
from operator import index as integer_index
from typing import TYPE_CHECKING, Any

import numpy as np
import skia

from ..design import Design
from ..elements import Image, Span, Text, _color
from ..io.png_decode import decode_image

try:
    import datasets
    import huggingface_hub
    import huggingface_hub.errors
    from PIL import Image as PILImage
except ModuleNotFoundError as exc:
    if exc.name not in {"datasets", "huggingface_hub", "PIL"}:
        raise
    raise ImportError(
        "Crello support requires the 'crello' extra. Install with pip install '.[crello]'"
    ) from exc

if TYPE_CHECKING:
    from gd_renderer.io.png_decode import FastPngDecoder

REPO = "cyberagent/crello"
REQUIRED_FEATURES = {"text_line", "canvas_width", "canvas_height", "type", "image"}


# Design-level metadata the renderer never reads. Leaving these out cuts a row read ~4x.
UNUSED_FOR_RENDERING = (
    "preview",
    "title",
    "suitability",
    "keywords",
    "industries",
    "category",
    "format",
    "cluster_index",
    "length",
    "group",
    "color",
)


def resolve_revision(revision: str = "5.0.0") -> str:
    """Resolve a tag to its commit sha so the load cannot drift to another snapshot."""
    try:
        return huggingface_hub.dataset_info(REPO, revision=revision).sha or revision
    except (
        OSError,
        huggingface_hub.errors.HfHubHTTPError,
        huggingface_hub.errors.OfflineModeIsEnabled,
    ) as exc:
        warnings.warn(
            f"Could not resolve {revision} to a sha ({exc}). Using it as given.", stacklevel=2
        )
        return revision


def load_split(split: str, revision: str = "5.0.0") -> datasets.Dataset:
    """Load a split (or slice expression) from a pinned, verified snapshot."""
    dataset = datasets.load_dataset(REPO, revision=resolve_revision(revision), split=split)
    if not isinstance(dataset, datasets.Dataset):
        raise TypeError("Expected one indexed dataset split")
    missing = REQUIRED_FEATURES - set(dataset.features)
    if missing:
        raise RuntimeError(
            f"unexpected {REPO} snapshot: missing features {sorted(missing)}. "
            "load_dataset probably fell back to a stale local cache."
        )
    return dataset


def for_rendering(dataset: datasets.Dataset) -> datasets.Dataset:
    """Drop columns the renderer never reads and keep element images as undecoded bytes.

    Skia decodes the bytes faster than the PIL decode `datasets` would run on every row
    access. The view is built over the same Arrow table, because `cast_column` would rewrite
    the whole dataset to disk.
    """
    dataset = dataset.remove_columns([c for c in UNUSED_FOR_RENDERING if c in dataset.features])
    features = dataset.features.copy()
    features["image"] = datasets.List(datasets.Image(decode=False))
    return datasets.Dataset(
        dataset.data,
        info=datasets.DatasetInfo(features=features),
        split=dataset.split,
        indices_table=getattr(dataset, "_indices", None),
    )


def rendering_rows(dataset: datasets.Dataset, start: int, stop: int) -> Iterator[dict[str, Any]]:
    """Read small Arrow batches from a for_rendering view, preserving logical row order."""
    if getattr(dataset, "_indices", None) is not None or dataset.format["type"] is not None:
        for index in range(start, stop):
            yield dataset[index]
        return

    # Bound the number of rows with materialized image bytes, even for long shards.
    for offset in range(start, stop, 8):
        table = dataset.data.fast_slice(offset, min(8, stop - offset))
        yield from table.to_pylist()


def canvas_dims(example, features) -> tuple[int, int]:
    """Canvas size in pixels, whether the snapshot stores it as an int or a ClassLabel."""

    def dim(key: str) -> int:
        feature = features[key]
        value = example[key]
        if isinstance(feature, datasets.ClassLabel):
            return int(str(feature.int2str(int(value))))
        return int(value)

    return dim("canvas_width"), dim("canvas_height")


# Compiled once because the dataset encodes colors as rgba strings.
RGBA_PATTERN = re.compile(
    r"rgba?\(\s*(?P<r>[\d.]+)\s*,\s*(?P<g>[\d.]+)\s*,\s*(?P<b>[\d.]+)"
    r"(?:\s*,\s*(?P<a>[\d.]+))?\s*\)"
)


def _component_to_byte(value: float) -> int:
    """Convert a RGB(A) component expressed in [0, 1] or [0, 255] to byte."""
    if math.isnan(value):
        value = 0.0
    if 0.0 < value < 1.0:
        value *= 255.0
    return max(0, min(255, int(round(value))))


# Adjacent characters often carry identical style strings. Bound retention per worker.
@lru_cache(maxsize=256)
def _parse_rgba_color(value: str | None) -> int:
    if not value:
        return skia.ColorBLACK
    value = value.strip()
    match = RGBA_PATTERN.match(value)
    if match:
        r = _component_to_byte(float(match.group("r")))
        g = _component_to_byte(float(match.group("g")))
        b = _component_to_byte(float(match.group("b")))
        a_group = match.group("a")
        a = _component_to_byte(255 * float(a_group)) if a_group is not None else 255
        return skia.ColorSetARGB(a, r, g, b)
    if value.startswith("#"):
        digits = value.lstrip("#")
        return _color("#" + digits) if len(digits) in (6, 8) else skia.ColorBLACK
    if value.lower() == "transparent":
        return skia.ColorSetARGB(0, 0, 0, 0)
    return skia.ColorBLACK


def _ensure_length(values: Sequence[Any] | None, size: int, default: Any) -> list[Any]:
    result = [] if values is None else list(values[:size])
    if len(result) < size:
        result.extend([default] * (size - len(result)))
    return result


def _group_character_spans(
    text: str,
    bold_flags: Sequence[bool],
    italic_flags: Sequence[bool],
    colors: Sequence[str | None],
) -> tuple[list[list[int]], list[bool], list[bool], list[int]]:
    if not text:
        return [], [], [], []

    bold_seq = _ensure_length(bold_flags, len(text), False)
    italic_seq = _ensure_length(italic_flags, len(text), False)
    color_seq = [
        _parse_rgba_color(color) for color in _ensure_length(colors, len(text), "rgba(0, 0, 0, 1)")
    ]

    ranges: list[list[int]] = []
    span_bold: list[bool] = []
    span_italic: list[bool] = []
    span_colors: list[int] = []

    start = 0
    current_key = (bold_seq[0], italic_seq[0], color_seq[0])
    for index in range(1, len(text)):
        key = (bold_seq[index], italic_seq[index], color_seq[index])
        if key != current_key:
            ranges.append([start, index])
            span_bold.append(current_key[0])
            span_italic.append(current_key[1])
            span_colors.append(current_key[2])
            start = index
            current_key = key

    ranges.append([start, len(text)])
    span_bold.append(current_key[0])
    span_italic.append(current_key[1])
    span_colors.append(current_key[2])

    return ranges, span_bold, span_italic, span_colors


def _to_skia_image(
    image: PILImage.Image | dict[str, Any] | bytes | None,
    png_decoder: FastPngDecoder | None = None,
) -> skia.Image | None:
    """Convert a dataset image to a premultiplied Skia image in the surface's N32 order.

    Skia draws images in other orders through a pipeline about 7x slower. `image` is a
    decoded PIL image or the undecoded `{"bytes": ...}` entry, which Skia decodes directly.
    """
    if isinstance(image, dict):
        image = image.get("bytes")
    if image is None:
        return None
    if isinstance(image, bytes):
        return decode_image(image, png_decoder)

    # PIL's "BGRa"/"RGBa" packers premultiply with exact rounding while swizzling to N32 order.
    if not isinstance(image, PILImage.Image):
        raise TypeError("Expected PIL image or encoded bytes")
    pil_image = image.convert("RGBA")
    arr = np.frombuffer(pil_image.tobytes("raw", _N32_PIL_MODE), dtype=np.uint8)
    return skia.Image.fromarray(
        arr.reshape(pil_image.height, pil_image.width, 4),
        _N32_COLOR_TYPE,
        skia.AlphaType.kPremul_AlphaType,
    )


# skia-python binds kN32_ColorType as RGBA, so read the native order off a raster surface.
_N32_COLOR_TYPE = skia.Surface(1, 1).imageInfo().colorType()
_N32_PIL_MODE = "BGRa" if _N32_COLOR_TYPE == skia.ColorType.kBGRA_8888_ColorType else "RGBa"


def _decode_class_label_sequence(
    feature: datasets.ClassLabel,
    values: Sequence[int | None],
) -> list[str | None]:
    decoded = []
    for value in values:
        decoded_value = feature.int2str(int(value)) if value is not None else None
        decoded.append(decoded_value)
    return decoded


@dataclass
class DecodedElementFields:
    types: list[str | None]
    fonts: list[str | None]
    alignments: list[str | None]


def _decode_relevant_fields(
    example: dict[str, Any],
    features: datasets.Features,
) -> DecodedElementFields:
    type_feature = features["type"].feature  # type: ignore[index]
    font_feature = features["font"].feature  # type: ignore[index]
    align_feature = features["text_align"].feature  # type: ignore[index]

    return DecodedElementFields(
        types=_decode_class_label_sequence(type_feature, example["type"]),
        fonts=_decode_class_label_sequence(font_feature, example["font"]),
        alignments=_decode_class_label_sequence(align_feature, example["text_align"]),
    )


def _opacity(value: float | None) -> float:
    """Missing opacity means opaque. Out-of-range values are clamped to [0, 1]."""
    if value is None or math.isnan(value):
        return 1.0
    return min(1.0, max(0.0, float(value)))


def _convert_text_element(
    example: dict[str, Any],
    decoded: DecodedElementFields,
    index: int,
) -> Text | None:
    text = example["text"][index] or ""
    capitalize_flag = False
    capitalize_data = example.get("capitalize")
    if isinstance(capitalize_data, list):
        raw_capitalize = capitalize_data[index] if index < len(capitalize_data) else False
    else:
        raw_capitalize = capitalize_data
    if isinstance(raw_capitalize, str):
        capitalize_flag = raw_capitalize.strip().lower() == "true"
    elif isinstance(raw_capitalize, (int, float)):
        capitalize_flag = raw_capitalize != 0
    elif raw_capitalize is not None:
        capitalize_flag = bool(raw_capitalize)
    bold_flags = example["font_bold"][index] or []
    italic_flags = example["font_italic"][index] or []
    color_values = example["text_color"][index] or []
    lines = example.get("text_line")
    line_indices = lines[index] if lines is not None else None
    if capitalize_flag:
        text, (bold_flags, italic_flags, color_values, line_indices) = _uppercase(
            text, (bold_flags, italic_flags, color_values, line_indices)
        )
    if not text:
        return None
    box = _box(example, index, "text")
    if box is None:
        return None

    ranges, bold, italic, colors = _group_character_spans(
        text, bold_flags, italic_flags, color_values
    )
    if not ranges:
        return None

    font_name = decoded.fonts[index] or "Inter"
    text_align = decoded.alignments[index] or "left"
    font_size = float(example["font_size"][index] or 16.0)
    line_spacing = float(example["line_height"][index] or 1.0)
    letter_spacing = float(example["letter_spacing"][index] or 0.0)

    content = text
    if len(ranges) > 1:
        content = tuple(
            Span(
                text[start:end],
                color=_hex_color(colors[i]) if colors[i] != colors[0] else None,
                weight=(700 if bold[i] else 400) if bold[i] != bold[0] else None,
                italic=italic[i] if italic[i] != italic[0] else None,
            )
            for i, (start, end) in enumerate(ranges)
        )
    return Text(
        **box,
        content=content,
        font_family=font_name,
        font_size=font_size,
        align=text_align,
        line_spacing=line_spacing,
        letter_spacing=letter_spacing,
        color=_hex_color(colors[0]),
        weight=700 if bold[0] else 400,
        italic=italic[0],
        line_indices=line_indices,
    )


def _uppercase(text: str, per_character: tuple) -> tuple[str, tuple]:
    """Uppercase ``text`` and keep each per-character sequence aligned with it.

    A few characters grow when uppercased, such as "ß" into "SS". Each added character
    repeats the style and line index of the one it came from. Sequences whose length does
    not match the text are left as they are.
    """
    upper = text.upper()
    if len(upper) == len(text):
        return upper, per_character
    counts = [len(ch.upper()) for ch in text]
    expanded = tuple(
        [v for v, n in zip(values, counts, strict=True) for _ in range(n)]
        if values is not None and len(values) == len(text)
        else values
        for values in per_character
    )
    return upper, expanded


def _box(example, index: int, kind: str, image=None) -> dict[str, Any] | None:
    """Element geometry, or None when the element has no usable box and must be skipped."""
    box = dict(
        x=float(example["left"][index] or 0),
        y=float(example["top"][index] or 0),
        width=float(example["width"][index] or (image.width() if image else 0)),
        height=float(example["height"][index] or (image.height() if image else 0)),
        angle=float(example["angle"][index] or 0),
    )
    if not all(map(math.isfinite, box.values())) or box["width"] <= 0 or box["height"] <= 0:
        return None
    return dict(
        id=f"{example['id']}_{kind}_{index}",
        opacity=_opacity(example["opacity"][index]),
        **box,
    )


def _convert_image_like_element(
    example: dict[str, Any],
    index: int,
    element_type: str,
    png_decoder: FastPngDecoder | None,
) -> Image | None:
    skia_image = _to_skia_image(example["image"][index], png_decoder)
    if skia_image is None:
        return None
    box = _box(example, index, element_type.lower(), skia_image)
    if box is None:
        return None
    return Image(
        **box,
        image=skia_image,
        source_type=element_type,
    )


def convert_crello_example(
    example: dict[str, Any],
    features: datasets.Features,
    *,
    png_decoder: FastPngDecoder | None = None,
) -> list[Text | Image]:
    """Build typed elements in dataset paint order."""
    decoded = _decode_relevant_fields(example, features)
    elements = []
    for index, kind in enumerate(decoded.types):
        if kind == "TextElement":
            element = _convert_text_element(example, decoded, index)
        elif kind in {"ImageElement", "SvgElement", "SvgMaskElement", "ColoredBackground"}:
            element = _convert_image_like_element(example, index, kind, png_decoder)
        else:
            continue
        if element is not None:
            elements.append(element)
    return elements


def _hex_color(argb: int) -> str:
    rgb = f"#{argb & 0xFFFFFF:06X}"
    alpha = argb >> 24
    return rgb if alpha == 255 else f"{rgb}{alpha:02X}"


class Crello:
    """Open a Crello v5 split and convert each record to a :class:`~gd_renderer.Design` on access.

    Construction loads the split through Hugging Face Datasets and can download several gigabytes even for a slice. Use ``len(dataset)``, ``dataset[0]`` or iterate in dataset order. See :doc:`/guides/crello` for fonts and setup.

    Parameters
    ----------
    split
        Choose ``train``, ``validation``, ``test`` or a slice such as ``validation[:10]``.
    revision
        Dataset tag or commit. Pin a revision to repeat an analysis on the same records.
    png_decoder
        Overrides automatic selection of Wuffs or Skia for PNG images. See :doc:`/guides/native-acceleration`.
    """

    def __init__(
        self,
        split: str = "train",
        *,
        revision: str = "5.0.0",
        png_decoder: FastPngDecoder | None = None,
    ) -> None:
        """Load a split. Eligible PNGs use Wuffs when installed."""
        self.revision = revision
        self.png_decoder = png_decoder
        self._rows = for_rendering(load_split(split, revision))
        # Dataset.features returns a fresh copy on every access.
        self._features = self._rows.features

    def __len__(self) -> int:
        return len(self._rows)

    def _design(self, row) -> Design:
        features = self._features
        width, height = canvas_dims(row, features)
        elements = convert_crello_example(row, features, png_decoder=self.png_decoder)
        return Design(width, height, elements, id=row["id"])

    def __getitem__(self, item: int) -> Design:
        return self._design(self._rows[integer_index(item)])

    def __iter__(self) -> Iterator[Design]:
        for row in rendering_rows(self._rows, 0, len(self)):
            yield self._design(row)
