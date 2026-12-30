"""Read converted Crello fonts without accessing the network."""

import hashlib
import json
import re
from pathlib import Path

import skia

from ..fonts import FontRegistry
from ..fonts.repair import _dehint_if_broken, _flag_italic_if_unmarked


def normalize_font_family(s: str) -> str:
    """Lowercase a family name and reduce it to letters, digits and single spaces."""
    s = s.lower().strip()
    s = re.sub(r"[\s_\-]+", " ", s)  # collapse separators
    s = re.sub(r"[^a-z0-9 ]+", "", s)  # drop punctuation
    return s


# Design font names that should resolve to a differently named family, in normalized form.
FONT_SUBSTITUTIONS = {
    "arkana script": "arkana",
    "blogger": "blogger sans",
    "delius swash": "delius swash caps",
    "elsie swash": "elsie swash caps",
    "gluk glametrix": "gluk foglihtenno06",
    "gluk znikomitno25": "gluk foglihtenno06",
    "im fell": "im fell dw pica sc",
    "medieval sharp": "medievalsharp",
    "playlist caps": "playlist",
    "rissa typeface": "rissatypeface",
    "selima": "selima script",
    "six": "six caps",
    "v t323": "vt323",
}

# These are replacements for missing faces, not alternate names.
MISSING_FAMILY_REPLACEMENTS = {
    "different summer": "montserrat",
    "dukomdesign constantine": "montserrat",
}


class _CrelloRegistry(FontRegistry):
    """Resolve dataset aliases before checking for missing families."""

    _source: Path

    @staticmethod
    def _key(family: str) -> str:
        name = normalize_font_family(family)
        return FONT_SUBSTITUTIONS.get(name, name)

    @staticmethod
    def _fallback(family: str) -> str:
        return MISSING_FAMILY_REPLACEMENTS.get(family, family)


def load_crello_fonts(
    directory: str | Path, *, font_cache_dir: str | Path | None = None
) -> FontRegistry:
    """Load converted Crello fonts and their family aliases without network access.

    Parameters
    ----------
    directory
        Directory created by the conversion script in :doc:`/guides/crello`.
    font_cache_dir
        Optional directory for reusing repaired fonts across runs.
    """
    root = Path(directory).resolve(strict=True)
    manifest = json.loads((root / "crello-fonts.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not manifest:
        raise ValueError("Invalid Crello font manifest")
    registry = _CrelloRegistry(font_cache_dir=font_cache_dir)
    registry._source = root
    faces = []
    for entry in manifest:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("file"), str)
            or not isinstance(entry.get("family"), str)
        ):
            raise ValueError("Invalid Crello font manifest")
        name = entry["file"]
        if not re.fullmatch(r"[a-f0-9]{64}\.(ttf|otf)", name) or (root / name).is_symlink():
            raise ValueError(f"Invalid font filename: {name}")
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != name[:64]:
            raise ValueError(f"Font checksum mismatch: {name}")
        face = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(data))
        if face is None:
            raise ValueError(f"Invalid font: {name}")
        face, data = _flag_italic_if_unmarked(face, data, entry)
        face = _dehint_if_broken(face, data, registry._cache)
        key = normalize_font_family(entry["family"])
        aliases = {
            normalize_font_family(n) for n in (entry.get("fontFamily"), face.getFamilyName()) if n
        }
        faces.append((face, key, aliases))
        if key:
            registry._register(face, key, key)
    # A dataset key takes priority over another face's embedded name.
    primary = {key for _, key, _ in faces}
    for face, _, aliases in faces:
        for alias in aliases - primary - {""}:
            registry._register(face, alias, alias)
    return registry
