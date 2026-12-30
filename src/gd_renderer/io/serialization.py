"""Design JSON codec. Only local PNG assets are supported."""

import base64
import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import fields
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

import fastjsonschema
import skia

from ..design import Design
from ..elements import Ellipse, Image, Rectangle, Span, Text
from .output import write_bytes
from .png_decode import load_image

_TYPES = {"text": Text, "image": Image, "rectangle": Rectangle, "ellipse": Ellipse}


@cache
def _validator() -> Callable[[dict], Any]:
    schema = files("gd_renderer.io").joinpath("design.schema.json").read_text(encoding="utf8")
    return cast(Callable[[dict], Any], fastjsonschema.compile(json.loads(schema)))


def _check_numbers(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Design numbers must be finite")
    if isinstance(value, dict):
        for item in value.values():
            _check_numbers(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_numbers(item)


def _validate(data):
    _check_numbers(data)
    try:
        _validator()(data)
    except fastjsonschema.JsonSchemaException as exc:
        raise ValueError(f"Invalid design: {exc}") from exc


def _local(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or "\\" in str(name) or ":" in str(name):
        raise ValueError("Asset paths must be relative to the document")
    target = (root / path).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Asset path escapes the document directory")
    return target


def _fields(value):
    return {
        f.name: getattr(value, f.name) for f in fields(value) if getattr(value, f.name) is not None
    }


def _encode(design, root=None, folder=None):
    elements = []
    assets = {}
    for element in design.elements:
        entry = _fields(element)
        entry["type"] = type(element).__name__.lower()
        if isinstance(element, Text):
            if element.line_indices is not None:
                entry["line_indices"] = list(element.line_indices)
            if not isinstance(element.content, str):
                entry["content"] = [_fields(run) for run in element.content]
        if isinstance(element, Image):
            encoded = element.image.encodeToData(skia.kPNG, 100)
            if encoded is None:
                raise ValueError("Cannot encode image as PNG")
            png = bytes(encoded)
            if folder is None:
                entry["image"] = {"png_base64": base64.b64encode(png).decode("ascii")}
            else:
                target = folder / (hashlib.sha256(png).hexdigest() + ".png")
                if target.is_symlink():
                    raise ValueError("Invalid asset destination")
                assets[target] = png
                entry["image"] = {"path": target.relative_to(root).as_posix()}
        elements.append(entry)
    data = dict(
        width=design.width,
        height=design.height,
        id=design.id,
        background=design.background,
        elements=elements,
    )
    _validate(data)
    return data, assets


def to_dict(design: Design) -> dict[str, Any]:
    return _encode(design)[0]


def _dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)


def to_json(design: Design) -> str:
    return _dump(to_dict(design))


def save(design: Design, path: Path, assets_dir: str | Path | None) -> None:
    root = path.parent.resolve()
    folder = _local(root, assets_dir) if assets_dir is not None else None
    data, assets = _encode(design, root, folder)
    if root / path.name in assets:
        raise ValueError("Invalid asset destination")
    payload = _dump(data) + "\n"
    for target, png in assets.items():
        if not target.exists():
            write_bytes(target, png)
        elif target.read_bytes() != png:
            raise ValueError(f"Existing asset has unexpected contents: {target.name}")
    write_bytes(path, payload.encode("utf8"))


def _decode(png):
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected PNG image data")
    try:
        return load_image(png)
    except ValueError as exc:
        raise ValueError("Invalid PNG image") from exc


def load(path: Path) -> Design:
    return from_json(path.read_text(encoding="utf8"), root=path.parent.resolve())


def from_json(payload: str, *, root: Path | None = None) -> Design:
    data = json.loads(payload)
    return from_dict(data, root=root)


def from_dict(data: dict[str, Any], *, root: Path | None = None) -> Design:
    _validate(data)
    data = data.copy()
    elements = []
    assets = {}
    for item in data.pop("elements"):
        entry = item.copy()
        cls = _TYPES[entry.pop("type")]
        if cls is Text:
            if isinstance(entry["content"], list):
                entry["content"] = tuple(Span(**run) for run in entry["content"])
            if "line_indices" in entry:
                entry["line_indices"] = tuple(entry["line_indices"])
        if cls is Image:
            source = entry["image"]
            if "path" in source:
                if root is None:
                    raise ValueError("External assets require Design.load(path)")
                target = _local(root, source["path"])
                if not target.is_file():
                    raise ValueError(f"Missing PNG asset: {source['path']}")
                if target not in assets:
                    assets[target] = _decode(target.read_bytes())
                entry["image"] = assets[target]
            else:
                encoded = source["png_base64"]
                if encoded not in assets:
                    assets[encoded] = _decode(base64.b64decode(encoded, validate=True))
                entry["image"] = assets[encoded]
        elements.append(cls(**entry))
    return Design(elements=elements, **data)
