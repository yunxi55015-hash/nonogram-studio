"""Image -> nonogram puzzle generation with guaranteed unique solutions.

Pipeline: load grayscale pixels -> resize to the target grid -> threshold
(optionally with Floyd-Steinberg dithering) -> derive clues -> verify the
puzzle has exactly one solution. If it does not, repair it: find a second
solution, flip one cell where it differs from the picture, and repeat.
Each flip changes the picture as little as possible (one cell), and the
loop terminates because every flip strictly reduces the set of alternative
solutions consistent with the new clues... in practice a handful of flips
suffices; a cap guards pathological inputs.

Uniqueness verification counts solutions with the exact solver's line DP
plus DFS branching, stopping as soon as a second solution is found, so
"unique" is a proof, not a heuristic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .solver import (
    EMPTY,
    FILLED,
    UNKNOWN,
    Puzzle,
    _Budget,
    _branch_cell,
    _copy,
    _propagate,
    clues_for_bitmap,
    solve,
)

Bitmap = List[List[int]]  # 1 = filled, 0 = empty


# --------------------------------------------------------------------------
# Solution counting (uniqueness proof)
# --------------------------------------------------------------------------

def _count(puzzle: Puzzle, grid, budget: _Budget, limit: int,
           found: list) -> int:
    status = _propagate(puzzle, grid, budget)
    if status == "solved":
        found.append(_copy(grid))
        return 1
    if status != "stuck":
        return 0
    cell = _branch_cell(puzzle, grid)
    if cell is None:
        found.append(_copy(grid))
        return 1
    x, y = cell
    total = 0
    for value in (FILLED, EMPTY):
        trial = _copy(grid)
        trial[y][x] = value
        total += _count(puzzle, trial, budget, limit, found)
        if total >= limit:
            break
    return total


def count_solutions(puzzle: Puzzle, limit: int = 2,
                    work_limit: Optional[int] = 2_000_000):
    """Return (count_capped_at_limit, solutions_found, work_units)."""
    budget = _Budget(work_limit)
    found: list = []
    grid = [[UNKNOWN] * puzzle.width for _ in range(puzzle.height)]
    n = _count(puzzle, grid, budget, limit, found)
    return n, found, budget.used


def bitmap_to_puzzle(bitmap: Bitmap) -> Puzzle:
    return clues_for_bitmap(
        ["".join("#" if c else "." for c in row) for row in bitmap]
    )


def make_unique(bitmap: Bitmap, max_flips: int = 200):
    """Flip cells until the derived puzzle has exactly one solution.

    Returns (bitmap, flips) where flips is a list of (x, y) changed.
    Raises ValueError if uniqueness cannot be reached within max_flips.
    """
    bmp = [row[:] for row in bitmap]
    flips: List[Tuple[int, int]] = []
    for _ in range(max_flips + 1):
        puzzle = bitmap_to_puzzle(bmp)
        n, found, _work = count_solutions(puzzle, limit=2)
        if n == 1:
            return bmp, flips
        if n == 0:  # cannot happen: the picture itself is a solution
            raise ValueError("puzzle has no solution (internal error)")
        # Flip the first cell where an alternative solution differs
        # from the picture (found[0] may be either one).
        alt = next(
            (sol for sol in found
             if any((sol[y][x] == FILLED) != bool(bmp[y][x])
                    for y in range(len(bmp)) for x in range(len(bmp[0])))),
            found[0],
        )
        flipped = False
        for y, row in enumerate(bmp):
            for x, cell in enumerate(row):
                if (alt[y][x] == FILLED) != bool(cell):
                    bmp[y][x] = 1 - cell
                    flips.append((x, y))
                    flipped = True
                    break
            if flipped:
                break
        if not flipped:
            raise ValueError("alternative solution identical to picture")
    raise ValueError(f"could not make puzzle unique within {max_flips} flips")


# --------------------------------------------------------------------------
# Difficulty rating
# --------------------------------------------------------------------------

def rate_difficulty(puzzle: Puzzle) -> dict:
    """Rate by how much machinery solving needs.

    propagation-only = easy; probing needed = medium; search branching
    (nodes > 0) = hard. Work units break ties.
    """
    budget = _Budget(None)
    grid = [[UNKNOWN] * puzzle.width for _ in range(puzzle.height)]
    status = _propagate(puzzle, grid, budget)
    if status == "solved":
        return {"level": "easy", "work": budget.used, "nodes": 0,
                "propagation_only": True}
    result = solve(puzzle)
    level = "hard" if result.nodes > 0 else "medium"
    return {"level": level, "work": result.work, "nodes": result.nodes,
            "propagation_only": False}


# --------------------------------------------------------------------------
# Image loading (stdlib formats; Pillow optional for PNG/JPEG/...)
# --------------------------------------------------------------------------

def load_grayscale(path: str) -> List[List[int]]:
    """Load an image as rows of gray values 0-255.

    Stdlib: PGM/PPM/PBM (P2/P3/P5/P6/P1/P4), and plain-text bitmaps
    ('#'/'..' rows). Anything else needs Pillow (pip install pillow).
    """
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] in (b"P1", b"P2", b"P3", b"P4", b"P5", b"P6"):
        return _parse_netpbm(data)
    try:
        text = data.decode("utf-8")
        rows = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if rows and all(set(r) <= set("#.01 ") for r in rows):
            return [[0 if c in "#1" else 255 for c in r if c != " "]
                    for r in rows]
    except UnicodeDecodeError:
        pass
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        raise ValueError(
            f"cannot read {path!r} with the standard library; "
            "install Pillow (pip install pillow) for PNG/JPEG/etc., "
            "or convert to PGM/PPM"
        )
    img = Image.open(path).convert("L")
    w, h = img.size
    px = list(img.getdata())
    return [px[y * w:(y + 1) * w] for y in range(h)]


def _parse_netpbm(data: bytes) -> List[List[int]]:
    tokens: List[bytes] = []
    i, n = 0, len(data)
    # Header: magic, width, height, [maxval]; '#' starts a comment.
    while len(tokens) < 4:
        while i < n and data[i:i + 1].isspace():
            i += 1
        if i < n and data[i:i + 1] == b"#":
            while i < n and data[i:i + 1] not in b"\n\r":
                i += 1
            continue
        j = i
        while j < n and not data[j:j + 1].isspace():
            j += 1
        tokens.append(data[i:j])
        i = j
        if tokens[0] in (b"P1", b"P4") and len(tokens) == 3:
            break
    magic = tokens[0]
    width, height = int(tokens[1]), int(tokens[2])
    maxval = int(tokens[3]) if len(tokens) > 3 else 1
    if magic in (b"P1", b"P2", b"P3"):  # ASCII
        vals = [int(t) for t in data[i:].split()]
    else:  # binary; single whitespace after header
        i += 1
        raw = data[i:]
        if magic == b"P4":
            vals = []
            stride = (width + 7) // 8
            for y in range(height):
                for x in range(width):
                    byte = raw[y * stride + x // 8]
                    vals.append((byte >> (7 - x % 8)) & 1)
        elif maxval > 255:
            vals = [int.from_bytes(raw[k:k + 2], "big")
                    for k in range(0, width * height * (3 if magic == b"P6" else 1) * 2, 2)]
        else:
            vals = list(raw[:width * height * (3 if magic == b"P6" else 1)])
    gray: List[List[int]] = []
    if magic in (b"P3", b"P6"):
        it = iter(vals)
        flat = [round(0.299 * r + 0.587 * g + 0.114 * b)
                for r, g, b in zip(it, it, it)]
    else:
        flat = vals
    scale = 255 / maxval if maxval else 1
    for y in range(height):
        row = flat[y * width:(y + 1) * width]
        if magic in (b"P1", b"P4"):  # 1 = black
            gray.append([0 if v else 255 for v in row])
        else:
            gray.append([min(255, round(v * scale)) for v in row])
    return gray


# --------------------------------------------------------------------------
# Resize + threshold
# --------------------------------------------------------------------------

def resize_gray(gray: Sequence[Sequence[int]], width: int,
                height: int) -> List[List[float]]:
    """Box-average resize (area sampling), good for downscaling photos."""
    sh, sw = len(gray), len(gray[0])
    out: List[List[float]] = []
    for y in range(height):
        y0, y1 = y * sh / height, (y + 1) * sh / height
        row = []
        for x in range(width):
            x0, x1 = x * sw / width, (x + 1) * sw / width
            total, weight = 0.0, 0.0
            for sy in range(int(y0), min(sh, int(y1) + 1)):
                wy = min(y1, sy + 1) - max(y0, sy)
                if wy <= 0:
                    continue
                for sx in range(int(x0), min(sw, int(x1) + 1)):
                    wx = min(x1, sx + 1) - max(x0, sx)
                    if wx <= 0:
                        continue
                    total += gray[sy][sx] * wx * wy
                    weight += wx * wy
            row.append(total / weight if weight else 255.0)
        out.append(row)
    return out


def threshold(gray: Sequence[Sequence[float]], level: int = 128,
              invert: bool = False, dither: bool = False) -> Bitmap:
    h, w = len(gray), len(gray[0])
    work = [list(map(float, row)) for row in gray]
    out: Bitmap = [[0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            dark = work[y][x] < level
            out[y][x] = 1 if dark != invert else 0
            if dither:
                err = work[y][x] - (0 if dark else 255)
                for dx, dy, f in ((1, 0, 7 / 16), (-1, 1, 3 / 16),
                                  (0, 1, 5 / 16), (1, 1, 1 / 16)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and ny < h:
                        work[ny][nx] += err * f
    return out


# --------------------------------------------------------------------------
# Top-level generation + export
# --------------------------------------------------------------------------

@dataclass
class Generated:
    puzzle: Puzzle
    bitmap: Bitmap
    flips: List[Tuple[int, int]]
    difficulty: dict

    def to_dict(self, title: str = "Untitled") -> dict:
        return {
            "title": title,
            "width": self.puzzle.width,
            "height": self.puzzle.height,
            "rows": [list(c) for c in self.puzzle.rows],
            "cols": [list(c) for c in self.puzzle.cols],
            "solution": ["".join("#" if c else "." for c in row)
                         for row in self.bitmap],
            "unique": True,
            "repair_flips": len(self.flips),
            "difficulty": self.difficulty,
        }

    def to_text(self) -> str:
        lines = [f"{self.puzzle.width} {self.puzzle.height}"]
        for clue in self.puzzle.rows + self.puzzle.cols:
            lines.append(" ".join(map(str, clue)) if clue else "0")
        return "\n".join(lines) + "\n"


def generate_from_gray(gray, width: int, height: int, level: int = 128,
                       invert: bool = False, dither: bool = False) -> Generated:
    small = resize_gray(gray, width, height)
    bitmap = threshold(small, level, invert, dither)
    bitmap, flips = make_unique(bitmap)
    puzzle = bitmap_to_puzzle(bitmap)
    return Generated(puzzle, bitmap, flips, rate_difficulty(puzzle))


def generate_from_bitmap(bitmap: Bitmap) -> Generated:
    bitmap, flips = make_unique(bitmap)
    puzzle = bitmap_to_puzzle(bitmap)
    return Generated(puzzle, bitmap, flips, rate_difficulty(puzzle))
