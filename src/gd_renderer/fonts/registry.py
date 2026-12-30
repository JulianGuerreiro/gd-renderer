"""Shared font resources."""

import re
from pathlib import Path
from typing import NamedTuple

import skia

from .repair import _dehint_if_broken


def _weight_faces(face, index):
    if not face.getTableSize(int.from_bytes(b"fvar")):
        return
    position = skia.FontArguments.VariationPosition
    for axis in face.getVariationDesignParameters():
        if axis.tag != int.from_bytes(b"wght"):
            continue
        for weight in range(100, 1000, 100):
            if axis.min <= weight <= axis.max and weight != face.fontStyle().weight():
                coords = position.Coordinates([position.Coordinate(axis.tag, weight)])
                args = skia.FontArguments().setCollectionIndex(index)
                clone = face.makeClone(args.setVariationDesignPosition(position(coords)))
                if clone is None:
                    raise ValueError(
                        f"Cannot instantiate {face.getFamilyName()} at weight {weight}"
                    )
                yield clone


class FontStyle(NamedTuple):
    """The weight, italic setting and width class of a registered font.

    ``weight`` describes thickness (400 regular, 700 bold). ``italic`` includes oblique faces. ``width`` is Skia’s width class (5 is normal), independent of pixel size.
    """

    weight: int
    italic: bool
    width: int


class FontRegistry:
    """Share explicitly registered font files across renderers.

    A family groups faces such as regular and bold. Use :meth:`styles` to check which faces you have. Skia can substitute a style within a known family even with strict font handling.

    Parameters
    ----------
    font_cache_dir
        Optional directory for repaired font files. Set it to reuse repairs across runs. Original files stay unchanged.
    """

    def __init__(self, *, font_cache_dir: str | Path | None = None) -> None:
        self._provider = skia.textlayout.TypefaceFontProvider()
        self._cache = Path(font_cache_dir) if font_cache_dir is not None else None
        self._paths: dict[Path, None] = {}
        self._names: dict[str, str] = {}
        self._styles: dict[str, set[FontStyle]] = {}
        # Counts registrations so renderers know when to rebuild their font lookups.
        self._version = 0

    @classmethod
    def _from_path(
        cls, path: str | Path, *, font_cache_dir: str | Path | None = None
    ) -> "FontRegistry":
        registry = cls(font_cache_dir=font_cache_dir)
        path = Path(path)
        if path.is_dir():
            registry.add_directory(path)
        else:
            registry.add_file(path)
        return registry

    def families(self) -> tuple[str, ...]:
        """Return original family names in alphabetical order."""
        return tuple(sorted(self._names.values(), key=str.casefold))

    def has(self, family: str) -> bool:
        """Check whether this registry contains the requested family."""
        return self._key(family) in self._names

    def styles(self, family: str) -> tuple[FontStyle, ...]:
        """Return the available styles, or an empty tuple for an unknown family."""
        return tuple(sorted(self._styles.get(self._key(family), ())))

    @staticmethod
    def _key(family: str) -> str:
        return re.sub(r"[\s_\-]+", " ", family.strip().casefold())

    @staticmethod
    def _fallback(family: str) -> str:
        """Adapters can supply a substitute after a missing family is reported."""
        return family

    def add_file(self, path: str | Path) -> None:
        """Register a TTF, OTF or TTC file once, including collection faces.

        Variable fonts provide standard weights from 100 to 900 within their weight axis range.
        """
        path = Path(path).resolve(strict=True)
        if path in self._paths:
            return
        if not path.is_file() or path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
            raise ValueError(f"Unsupported font file: {path}")
        raw = path.read_bytes()
        collection = raw.startswith(b"ttcf")
        count = int.from_bytes(raw[8:12], "big") if collection else 1
        if count < 1 or count > len(raw) // 4:
            raise ValueError(f"Invalid font file: {path}")
        data = skia.Data.MakeWithCopy(raw)
        faces = []
        for i in range(count):
            face = skia.Typeface.MakeFromData(data, i)
            if face is None or not face.getFamilyName().strip():
                raise ValueError(f"Invalid font face {i} in {path}")
            # Repairs target individual font files, not collection containers.
            if not collection:
                face = _dehint_if_broken(face, raw, self._cache)
            faces.append(face)
            faces.extend(_weight_faces(face, i))
        for face in faces:
            name = face.getFamilyName()
            key = self._key(name)
            self._register(face, key, name)
        self._paths[path] = None

    def _register(self, face: skia.Typeface, key: str, name: str) -> None:
        self._provider.registerTypeface(face, key)
        self._version += 1
        self._names.setdefault(key, name)
        style = face.fontStyle()
        self._styles.setdefault(key, set()).add(
            FontStyle(style.weight(), style.slant() != skia.FontStyle.kUpright_Slant, style.width())
        )

    def add_directory(self, path: str | Path) -> None:
        """Recursively register supported files in a deterministic order."""
        root = Path(path)
        if not root.is_dir():
            raise NotADirectoryError(root)
        for file in sorted(root.rglob("*")):
            if file.is_file() and file.suffix.lower() in {".ttf", ".otf", ".ttc"}:
                self.add_file(file)
