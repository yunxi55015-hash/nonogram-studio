"""Command line: image -> unique-solution nonogram puzzle.

Examples:
    python -m nonogram_studio photo.pgm --size 15
    python -m nonogram_studio logo.png --width 20 --height 12 --dither -o puzzle.json
    python -m nonogram_studio drawing.txt --format text
"""

from __future__ import annotations

import argparse
import json
import sys

from .generate import generate_from_gray, load_grayscale


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="nonogram-studio",
        description="Turn an image into a nonogram puzzle with a "
                    "guaranteed unique solution.")
    p.add_argument("image", help="image file (PGM/PPM/PBM/text bitmap; "
                                 "PNG/JPEG need Pillow)")
    p.add_argument("--size", type=int, default=15,
                   help="square grid size (default 15)")
    p.add_argument("--width", type=int, help="grid width (overrides --size)")
    p.add_argument("--height", type=int, help="grid height (overrides --size)")
    p.add_argument("--threshold", type=int, default=128,
                   help="dark/light cutoff 0-255 (default 128)")
    p.add_argument("--invert", action="store_true",
                   help="filled cells are the light parts")
    p.add_argument("--dither", action="store_true",
                   help="Floyd-Steinberg dithering before thresholding")
    p.add_argument("--format", choices=("json", "text"), default="json")
    p.add_argument("--title", default="Untitled")
    p.add_argument("-o", "--output", help="write here instead of stdout")
    args = p.parse_args(argv)

    width = args.width or args.size
    height = args.height or args.size
    if not (1 <= width <= 60 and 1 <= height <= 60):
        p.error("width/height must be between 1 and 60")
    try:
        gray = load_grayscale(args.image)
        gen = generate_from_gray(gray, width, height, args.threshold,
                                 args.invert, args.dither)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    out = (json.dumps(gen.to_dict(args.title), indent=2) + "\n"
           if args.format == "json" else gen.to_text())
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(out)
    else:
        sys.stdout.write(out)
    print(f"# {width}x{height} unique solution guaranteed; "
          f"repair flips: {len(gen.flips)}; "
          f"difficulty: {gen.difficulty['level']} "
          f"(work {gen.difficulty['work']}, nodes {gen.difficulty['nodes']})",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
