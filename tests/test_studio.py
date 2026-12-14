"""Tests for generation, uniqueness, IO. Plain-python runnable:

    python tests/test_studio.py        (or: pytest)
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nonogram_studio.generate import (  # noqa: E402
    bitmap_to_puzzle,
    count_solutions,
    generate_from_bitmap,
    generate_from_gray,
    load_grayscale,
    make_unique,
    resize_gray,
    threshold,
)
from nonogram_studio.solver import parse_puzzle, verify  # noqa: E402

HEART = [
    [0, 1, 1, 0, 1, 1, 0],
    [1, 1, 1, 1, 1, 1, 1],
    [1, 1, 1, 1, 1, 1, 1],
    [0, 1, 1, 1, 1, 1, 0],
    [0, 0, 1, 1, 1, 0, 0],
    [0, 0, 0, 1, 0, 0, 0],
]

# Classic ambiguous pattern: two diagonal solutions.
AMBIGUOUS = [[1, 0], [0, 1]]


def test_count_solutions_detects_ambiguity():
    n, found, _ = count_solutions(bitmap_to_puzzle(AMBIGUOUS), limit=2)
    assert n == 2 and len(found) == 2


def test_make_unique_repairs_ambiguous():
    bmp, flips = make_unique(AMBIGUOUS)
    assert flips, "expected at least one repair flip"
    n, _, _ = count_solutions(bitmap_to_puzzle(bmp), limit=2)
    assert n == 1


def test_generate_heart_unique_and_verifies():
    gen = generate_from_bitmap(HEART)
    n, found, _ = count_solutions(gen.puzzle, limit=2)
    assert n == 1
    assert verify(gen.puzzle, found[0])
    assert gen.difficulty["level"] in ("easy", "medium", "hard")


def test_threshold_and_dither():
    gray = [[0, 255], [128, 64]]
    assert threshold(gray, 128) == [[1, 0], [0, 1]]
    assert threshold(gray, 128, invert=True) == [[0, 1], [1, 0]]
    d = threshold([[128] * 8 for _ in range(8)], 128, dither=True)
    filled = sum(sum(r) for r in d)
    assert 16 <= filled <= 48  # roughly half


def test_resize_box_average():
    gray = [[0, 0], [255, 255]]
    assert resize_gray(gray, 1, 1)[0][0] == 127.5
    assert resize_gray(gray, 2, 2) == [[0.0, 0.0], [255.0, 255.0]]


def test_generate_from_gray_photo_like():
    # Radial gradient "photo" -> 12x12 puzzle, must be unique.
    gray = [[min(255, int(((x - 30) ** 2 + (y - 30) ** 2) ** 0.5 * 6))
             for x in range(60)] for y in range(60)]
    gen = generate_from_gray(gray, 12, 12)
    n, _, _ = count_solutions(gen.puzzle, limit=2)
    assert n == 1


def test_pgm_roundtrip_and_cli_formats():
    with tempfile.NamedTemporaryFile("wb", suffix=".pgm",
                                     delete=False) as fh:
        fh.write(b"P5\n4 4\n255\n" + bytes(
            [0, 255, 255, 0, 255, 0, 0, 255,
             255, 0, 0, 255, 0, 255, 255, 0]))
        path = fh.name
    try:
        gray = load_grayscale(path)
        assert gray[0] == [0, 255, 255, 0]
        gen = generate_from_gray(gray, 4, 4)
        data = json.loads(json.dumps(gen.to_dict("ring")))
        assert data["unique"] is True and data["width"] == 4
        puzzle = parse_puzzle(gen.to_text())
        assert puzzle.rows == gen.puzzle.rows
        assert puzzle.cols == gen.puzzle.cols
    finally:
        os.unlink(path)


def test_text_bitmap_input():
    with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                     delete=False) as fh:
        fh.write("#.#\n.#.\n#.#\n")
        path = fh.name
    try:
        assert load_grayscale(path) == [[0, 255, 0], [255, 0, 255],
                                        [0, 255, 0]]
    finally:
        os.unlink(path)


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items())
             if k.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {exc!r}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
