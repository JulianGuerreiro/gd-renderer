"""Extract a trusted local Crello archive once. No network or renderer required."""

import argparse
import hashlib
import json
import pickle
from pathlib import Path


class _DataOnly(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError("Crello font data must not reference globals")


def convert(source: Path, destination: Path) -> int:
    with source.open("rb") as stream:
        families = _DataOnly(stream).load()
    files = {}
    faces = []
    for family, entries in families.items():
        for entry in entries:
            data = entry["bytes"]
            ext = {b"OTTO": "otf", b"\x00\x01\x00\x00": "ttf"}.get(data[:4])
            if not ext or not isinstance(family, str) or not family.strip():
                raise ValueError(f"Invalid font in family {family!r}")
            name = hashlib.sha256(data).hexdigest() + "." + ext
            files[name] = data
            faces.append(
                dict(
                    file=name,
                    family=family,
                    fontFamily=entry.get("fontFamily"),
                    fontStyle=entry.get("fontStyle"),
                )
            )
    if not faces:
        raise ValueError("Empty font archive")
    manifest = json.dumps(faces, indent=2, ensure_ascii=False)
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (destination / name).write_bytes(data)
    (destination / "crello-fonts.json").write_text(manifest + "\n", encoding="utf-8")
    return len(faces)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Trusted local fonts.pickle only")
    parser.add_argument("destination", type=Path, help="New directory for fonts and manifest")
    args = parser.parse_args()
    print(f"Converted {convert(args.source, args.destination)} faces into {args.destination}")
