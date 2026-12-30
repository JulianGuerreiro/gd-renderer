"""Compare rendering, PNG export and measurement on a deterministic collection."""

import argparse
import platform
import tempfile
from functools import partial
from statistics import median
from time import perf_counter

from gd_renderer import Design, Ellipse, Text
from gd_renderer.measure import measure_dataset
from gd_renderer.rendering import BatchRenderer, Renderer, TextLayoutOptions
from gd_renderer.utils.diagnostics import diagnostics
from gd_renderer.utils.executor import _execute


def card(index):
    return Design(
        600,
        760,
        [
            Ellipse(x=160 + index % 80, y=100, width=224, height=224, color="#EF6248"),
            Text(
                x=48,
                y=164,
                width=504,
                height=240,
                font_size=88,
                content="Night\nSignals",
                angle=index % 9 - 4,
                color="#FFF3DC",
            ),
            Text(
                x=48,
                y=644,
                width=504,
                height=64,
                font_size=24,
                content=f"LIVE AT THE PIER / {index:04d}",
                color="#FFD994",
            ),
        ],
        background="#152439",
    )


def render_one(designs, size, renderer, index):
    renderer.render(designs[index], max_size=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--workers", type=int, nargs="+", default=[1])
    size = parser.add_mutually_exclusive_group()
    size.add_argument(
        "--max-size", type=int, default=512, help="Longest side in pixels (default 512)."
    )
    size.add_argument(
        "--native", action="store_true", help="Keep each design at its original size."
    )
    parser.add_argument("--crello", action="store_true", help="Use the Crello validation split.")
    parser.add_argument("--crello-fonts", help="Converted font directory for the Crello dataset.")
    parser.add_argument(
        "--stream", action="store_true", help="Include Crello row conversion in each timed pass."
    )
    args = parser.parse_args()
    if (args.crello_fonts or args.stream) and not args.crello:
        parser.error("--crello-fonts and --stream require --crello")
    if min(args.count, args.repeat, args.max_size, *args.workers) < 1:
        parser.error("Counts and dimensions must be positive")
    if args.native:
        args.max_size = None
    if max(args.workers) > 1 and platform.system() not in ("Linux", "Darwin"):
        parser.error("Use one worker outside Linux and macOS")
    fonts = None
    if args.crello:
        from gd_renderer.datasets import Crello, load_crello_fonts

        source = Crello(split=f"validation[:{args.count}]" if args.stream else "validation")
        if args.count > len(source):
            parser.error("Count exceeds the validation split")
        designs = source if args.stream else [source[i] for i in range(args.count)]
        if args.crello_fonts:
            fonts = load_crello_fonts(args.crello_fonts)
    else:
        designs = [card(i) for i in range(args.count)]
    print(diagnostics())
    if args.crello:
        print(f"Timed conversion={args.stream}, dataset fonts={bool(args.crello_fonts)}")
    print(
        f"Source: {'Crello validation' if args.crello else 'generated'}, "
        f"count={args.count}, max_size={args.max_size}, repeats={args.repeat}"
    )
    renderer = Renderer(
        fonts=fonts,
        missing_fonts="fallback",
        text_layout=TextLayoutOptions.crello() if args.crello else None,
    )

    render = partial(render_one, designs, args.max_size)

    print("workers   operation   median seconds   designs/s")
    with tempfile.TemporaryDirectory() as root:
        for workers in args.workers:
            batch = BatchRenderer(workers, renderer=renderer)
            operations = {
                "render": partial(_execute, render, workers, len(designs), renderer),
                "png": partial(batch.render, designs, root, max_size=args.max_size),
                "measure": partial(
                    measure_dataset,
                    designs,
                    renderer=renderer,
                    workers=workers,
                    max_size=args.max_size,
                ),
            }
            for name, operation in operations.items():
                operation()
                samples = []
                for _ in range(args.repeat):
                    start = perf_counter()
                    operation()
                    samples.append(perf_counter() - start)
                seconds = median(samples)
                print(f"{workers:7}   {name:9}   {seconds:14.4f}   {len(designs) / seconds:9.1f}")


if __name__ == "__main__":
    main()
