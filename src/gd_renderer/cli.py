"""Render a design JSON file or a directory of designs."""

import argparse
import time
from functools import partial
from pathlib import Path

from .design import Design
from .io.output import IMAGE_FORMATS, write_image
from .rendering import Renderer, TextLayoutOptions
from .utils.diagnostics import diagnostics, package_version
from .utils.executor import _execute


def _jobs(source: Path, output: Path) -> list[tuple[Path, Path]]:
    """Choose all destinations before starting concurrent writers."""
    if source.is_dir():
        if output.exists() and not output.is_dir():
            raise ValueError("Directory input requires an output directory")
        files = sorted(p for p in source.iterdir() if p.suffix.lower() == ".json" and p.is_file())
        if not files:
            raise ValueError(f"No JSON files in {source}")
        jobs = [(p, output / p.with_suffix(".png").name) for p in files]
    else:
        if not source.is_file() or source.suffix.lower() != ".json":
            raise ValueError(f"Expected a JSON file or directory: {source}")
        if output.suffix.lower() not in IMAGE_FORMATS:
            raise ValueError("Output filename must end in .png or .webp")
        jobs = [(source, output)]
    seen = set()
    for _, target in jobs:
        key = target.name.casefold()
        if key in seen:
            raise ValueError(f"Duplicate output name: {target.name}")
        seen.add(key)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Expected a regular output file: {target}")
    return jobs


def _render_file(jobs, max_size, renderer, index):
    source, target = jobs[index]
    try:
        image = renderer.render(Design.load(source), max_size=max_size)
        write_image(target, image)
    except (OSError, ValueError, RuntimeError, MemoryError) as exc:
        raise ValueError(f"{source}: {exc}") from exc


def _render(args: argparse.Namespace) -> int:
    jobs = _jobs(args.input, args.output)
    renderer = Renderer(
        fonts=args.fonts,
        missing_fonts="error" if args.strict_fonts else "warn",
        text_layout=TextLayoutOptions.crello() if args.crello else None,
    )

    render = partial(_render_file, jobs, args.max_size)
    _execute(render, args.workers if len(jobs) > 1 else 1, len(jobs), renderer)
    return len(jobs)


class _Check(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        print(diagnostics())
        parser.exit()


def main() -> None:
    """Run the gd-render command."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"gd-renderer {package_version()}")
    parser.add_argument("--check", action=_Check, nargs=0, help="Inspect Skia and font metrics.")
    parser.add_argument(
        "input", type=Path, metavar="INPUT", help="Design JSON file or directory of JSON files."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="PNG or WebP file, or a directory for batch PNGs.",
    )
    parser.add_argument(
        "--fonts", type=Path, help="Font file or directory (default: system fonts)."
    )
    parser.add_argument(
        "--max-size", type=int, help="Limit the longest side in pixels (default: original size)."
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Directory workers (default: 1, multiple workers on Linux and macOS).",
    )
    parser.add_argument(
        "--strict-fonts",
        action="store_true",
        help="Fail on missing font families instead of warning.",
    )
    parser.add_argument("--crello", action="store_true", help="Use Crello text layout.")
    args = parser.parse_args()
    if args.workers < 1 or (args.max_size is not None and args.max_size < 1):
        parser.error("--workers and --max-size must be positive")
    start = time.perf_counter()
    try:
        count = _render(args)
    except (OSError, ValueError, RuntimeError, MemoryError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    elapsed = time.perf_counter() - start
    noun = "design" if count == 1 else "designs"
    print(f"Rendered {count:,} {noun} in {elapsed:.2f} s ({count / elapsed:,.0f} designs/s).")


if __name__ == "__main__":
    main()
