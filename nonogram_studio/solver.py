"""Exact nonogram (picross / griddlers) solver.

Algorithm, in three layers:

1. **Exact line solving.** For a single row or column, a forward/backward
   dynamic program over the clue blocks determines, for every cell, whether
   it is filled in *all* placements consistent with the clue and the cells
   already known, empty in all of them, or still ambiguous. This is exact:
   no deduction a single line can make is ever missed.
2. **Propagation to a fixed point.** Rows and columns are re-solved whenever
   a crossing line changes, until nothing changes any more. Most published
   puzzles finish here.
3. **Probing + depth-first search.** If propagation stalls, each unknown
   cell is tentatively set both ways and propagated; a contradiction rules
   out that value, and cells both trials agree on are kept. Anything still
   ambiguous is resolved by branching on one cell (the one in the
   most-constrained line) and recursing.

The solver is deterministic: fixed iteration orders, no randomness, no
clock-based cutoffs. Budgets, when given, are counted in line solves
("work units"), so results are reproducible on any machine.

Standard library only. Python 3.9+.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

UNKNOWN = 0
FILLED = 1
EMPTY = 2

Clue = Tuple[int, ...]


@dataclass(frozen=True)
class Puzzle:
    """A nonogram puzzle: row clues top-to-bottom, column clues left-to-right.

    A clue is a tuple of run lengths, e.g. ``(3, 1)`` means a run of three
    filled cells, at least one empty cell, then a run of one. An empty
    tuple means the whole line is empty.
    """

    rows: Tuple[Clue, ...]
    cols: Tuple[Clue, ...]

    def __post_init__(self) -> None:
        for clue in self.rows + self.cols:
            if any(n <= 0 for n in clue):
                raise ValueError(f"clue runs must be positive, got {clue!r}")

    @property
    def width(self) -> int:
        return len(self.cols)

    @property
    def height(self) -> int:
        return len(self.rows)


@dataclass
class Result:
    """Outcome of :func:`solve`.

    ``grid`` is a list of rows; each cell is :data:`FILLED` or
    :data:`EMPTY` in a complete solution, and may still be
    :data:`UNKNOWN` if the work budget ran out. ``solved`` is True only
    when a complete grid satisfying every clue was found.
    """

    solved: bool
    grid: List[List[int]]
    work: int = 0  # line solves performed
    nodes: int = 0  # search branch points explored


def parse_puzzle(text: str) -> Puzzle:
    """Parse the plain-text puzzle format.

    Format::

        <width> <height>
        <row clue 1>          (height lines, space-separated run lengths)
        ...
        <column clue 1>       (width lines)
        ...

    A line containing just ``0`` (or blank) means an empty clue.
    Lines starting with ``#`` are comments and are ignored.
    """
    lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if not lines:
        raise ValueError("empty puzzle text")
    head = lines[0].split()
    if len(head) != 2:
        raise ValueError("first line must be '<width> <height>'")
    width, height = int(head[0]), int(head[1])
    body = lines[1:]
    if len(body) < height + width:
        raise ValueError(
            f"expected {height + width} clue lines, got {len(body)}"
        )

    def clue(s: str) -> Clue:
        if s in ("", "0"):
            return ()
        return tuple(int(tok) for tok in s.split())

    rows = tuple(clue(body[y]) for y in range(height))
    cols = tuple(clue(body[height + x]) for x in range(width))
    return Puzzle(rows=rows, cols=cols)


def format_grid(grid: Sequence[Sequence[int]]) -> str:
    """Render a grid as text: ``#`` filled, ``.`` empty, ``?`` unknown."""
    glyph = {FILLED: "#", EMPTY: ".", UNKNOWN: "?"}
    return "\n".join("".join(glyph[c] for c in row) for row in grid)


def clues_for_bitmap(bitmap: Sequence[str]) -> Puzzle:
    """Build a puzzle from a picture given as strings of ``#`` and ``.``."""
    height = len(bitmap)
    width = len(bitmap[0]) if height else 0
    if any(len(row) != width for row in bitmap):
        raise ValueError("bitmap rows must all have the same length")

    def runs(cells: Sequence[str]) -> Clue:
        out: List[int] = []
        run = 0
        for c in cells:
            if c == "#":
                run += 1
            elif run:
                out.append(run)
                run = 0
        if run:
            out.append(run)
        return tuple(out)

    rows = tuple(runs(row) for row in bitmap)
    cols = tuple(runs([bitmap[y][x] for y in range(height)]) for x in range(width))
    return Puzzle(rows=rows, cols=cols)


# --------------------------------------------------------------------------
# Exact line solving
# --------------------------------------------------------------------------

def solve_line(line: Sequence[int], clue: Clue) -> Optional[List[int]]:
    """Solve one line exactly.

    Returns a new list where every cell forced by the clue (given the
    already-known cells in ``line``) is set, or ``None`` if no placement
    of the clue blocks is consistent with the known cells.
    """
    length = len(line)
    k = len(clue)

    empty_before = [0] * (length + 1)
    filled_before = [0] * (length + 1)
    for i, cell in enumerate(line):
        empty_before[i + 1] = empty_before[i] + (cell == EMPTY)
        filled_before[i + 1] = filled_before[i] + (cell == FILLED)

    def no_empty(a: int, b: int) -> bool:
        return empty_before[b] - empty_before[a] == 0

    def no_filled(a: int, b: int) -> bool:
        return filled_before[b] - filled_before[a] == 0

    # fwd[j][i]: first j blocks fit inside line[0:i].
    fwd = [[False] * (length + 1) for _ in range(k + 1)]
    for i in range(length + 1):
        fwd[0][i] = no_filled(0, i)
    for j in range(1, k + 1):
        run = clue[j - 1]
        for i in range(1, length + 1):
            ok = fwd[j][i - 1] and line[i - 1] != FILLED
            s = i - run
            if not ok and s >= 0 and no_empty(s, i):
                if j == 1:
                    ok = fwd[0][s]
                else:
                    ok = s >= 1 and line[s - 1] != FILLED and fwd[j - 1][s - 1]
            fwd[j][i] = ok
    if not fwd[k][length]:
        return None

    # bwd[j][i]: blocks j..k-1 fit inside line[i:length].
    bwd = [[False] * (length + 2) for _ in range(k + 1)]
    for i in range(length + 1):
        bwd[k][i] = no_filled(i, length)
    for j in range(k - 1, -1, -1):
        run = clue[j]
        for i in range(length - 1, -1, -1):
            ok = line[i] != FILLED and bwd[j][i + 1]
            e = i + run
            if not ok and e <= length and no_empty(i, e):
                if j == k - 1:
                    ok = bwd[k][e]
                else:
                    ok = e < length and line[e] != FILLED and bwd[j + 1][e + 1]
            bwd[j][i] = ok

    # A cell can be empty iff some split point lets the blocks before it
    # end at or before it and the blocks after it start after it.
    can_empty = [False] * length
    for c in range(length):
        if line[c] == FILLED:
            continue
        for j in range(k + 1):
            if fwd[j][c] and bwd[j][c + 1]:
                can_empty[c] = True
                break

    # A cell can be filled iff some feasible block placement covers it.
    fill_mark = [0] * (length + 1)
    for j in range(k):
        run = clue[j]
        for s in range(length - run + 1):
            if not no_empty(s, s + run):
                continue
            left = (
                fwd[0][s]
                if j == 0
                else s >= 1 and line[s - 1] != FILLED and fwd[j][s - 1]
            )
            if not left:
                continue
            e = s + run
            right = (
                bwd[k][e]
                if j == k - 1
                else e < length and line[e] != FILLED and bwd[j + 1][e + 1]
            )
            if not right:
                continue
            fill_mark[s] += 1
            fill_mark[e] -= 1

    out = [UNKNOWN] * length
    covering = 0
    for c in range(length):
        covering += fill_mark[c]
        can_fill = covering > 0
        if not can_fill and not can_empty[c]:
            return None
        out[c] = UNKNOWN if (can_fill and can_empty[c]) else (
            FILLED if can_fill else EMPTY
        )
    return out


# --------------------------------------------------------------------------
# Propagation, probing, search
# --------------------------------------------------------------------------


def _line_consistent(line: Sequence[int], clue: Clue) -> bool:
    """Check a fully-known line against its clue."""
    runs: List[int] = []
    run = 0
    for cell in line:
        if cell == FILLED:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    if run:
        runs.append(run)
    return tuple(runs) == clue

class _Budget:
    __slots__ = ("used", "limit", "nodes")

    def __init__(self, limit: Optional[int]) -> None:
        self.used = 0
        self.limit = limit
        self.nodes = 0

    def charge(self) -> bool:
        self.used += 1
        return self.limit is None or self.used <= self.limit


def _propagate(
    puzzle: Puzzle,
    grid: List[List[int]],
    budget: _Budget,
    dirty_rows: Optional[set] = None,
    dirty_cols: Optional[set] = None,
) -> str:
    """Propagate line deductions to a fixed point, mutating ``grid``.

    Returns ``"solved"``, ``"stuck"``, ``"contradiction"`` or ``"budget"``.
    """
    width, height = puzzle.width, puzzle.height
    rows_todo = set(range(height)) if dirty_rows is None else set(dirty_rows)
    cols_todo = set(range(width)) if dirty_cols is None else set(dirty_cols)

    while rows_todo or cols_todo:
        while rows_todo:
            y = rows_todo.pop()
            line = grid[y]
            if UNKNOWN not in line:
                if not _line_consistent(line, puzzle.rows[y]):
                    return "contradiction"
                continue
            if not budget.charge():
                return "budget"
            solved = solve_line(line, puzzle.rows[y])
            if solved is None:
                return "contradiction"
            for x in range(width):
                if solved[x] != line[x]:
                    line[x] = solved[x]
                    cols_todo.add(x)
        while cols_todo:
            x = cols_todo.pop()
            line = [grid[y][x] for y in range(height)]
            if UNKNOWN not in line:
                if not _line_consistent(line, puzzle.cols[x]):
                    return "contradiction"
                continue
            if not budget.charge():
                return "budget"
            solved = solve_line(line, puzzle.cols[x])
            if solved is None:
                return "contradiction"
            for y in range(height):
                if solved[y] != line[y]:
                    grid[y][x] = solved[y]
                    rows_todo.add(y)

    if all(UNKNOWN not in row for row in grid):
        return "solved"
    return "stuck"


def _copy(grid: List[List[int]]) -> List[List[int]]:
    return [row[:] for row in grid]


def _probe(puzzle: Puzzle, grid: List[List[int]], budget: _Budget) -> str:
    """Exhaustive probing: try both values of every unknown cell.

    A value that leads to a contradiction is ruled out; cells both trials
    agree on are kept. Repeats until a full pass changes nothing.
    Mutates ``grid``; returns a status like :func:`_propagate`.
    """
    width, height = puzzle.width, puzzle.height
    while True:
        changed = False
        for y in range(height):
            for x in range(width):
                if grid[y][x] != UNKNOWN:
                    continue
                trials = []
                for value in (FILLED, EMPTY):
                    trial = _copy(grid)
                    trial[y][x] = value
                    status = _propagate(puzzle, trial, budget, {y}, {x})
                    if status == "budget":
                        return "budget"
                    trials.append(None if status == "contradiction" else trial)
                if trials[0] is None and trials[1] is None:
                    return "contradiction"
                if trials[0] is None or trials[1] is None:
                    keep = trials[1] if trials[0] is None else trials[0]
                    assert keep is not None
                    for yy in range(height):
                        grid[yy][:] = keep[yy]
                    changed = True
                else:
                    for yy in range(height):
                        for xx in range(width):
                            if (
                                grid[yy][xx] == UNKNOWN
                                and trials[0][yy][xx] != UNKNOWN
                                and trials[0][yy][xx] == trials[1][yy][xx]
                            ):
                                grid[yy][xx] = trials[0][yy][xx]
                                changed = True
                status = _propagate(puzzle, grid, budget)
                if status != "stuck":
                    return status
        if not changed:
            return "stuck"


def _branch_cell(puzzle: Puzzle, grid: List[List[int]]) -> Optional[Tuple[int, int]]:
    """Pick the unknown cell in the most-constrained row/column."""
    width, height = puzzle.width, puzzle.height
    row_unknown = [row.count(UNKNOWN) for row in grid]
    col_unknown = [
        sum(1 for y in range(height) if grid[y][x] == UNKNOWN)
        for x in range(width)
    ]
    best: Optional[Tuple[int, int]] = None
    best_score: Optional[int] = None
    for y in range(height):
        for x in range(width):
            if grid[y][x] == UNKNOWN:
                score = row_unknown[y] + col_unknown[x]
                if best_score is None or score < best_score:
                    best_score = score
                    best = (x, y)
    return best


def _search(
    puzzle: Puzzle, grid: List[List[int]], budget: _Budget, probe: bool
) -> Optional[List[List[int]]]:
    status = _propagate(puzzle, grid, budget)
    if status == "solved":
        return grid
    if status != "stuck":
        return None
    if probe:
        status = _probe(puzzle, grid, budget)
        if status == "solved":
            return grid
        if status != "stuck":
            return None
    cell = _branch_cell(puzzle, grid)
    if cell is None:
        return grid
    x, y = cell
    budget.nodes += 1
    for value in (FILLED, EMPTY):
        trial = _copy(grid)
        trial[y][x] = value
        found = _search(puzzle, trial, budget, probe)
        if found is not None:
            return found
        if budget.limit is not None and budget.used > budget.limit:
            return None
    return None


def solve(
    puzzle: Puzzle,
    *,
    probe: bool = True,
    work_limit: Optional[int] = None,
) -> Result:
    """Solve ``puzzle``, returning the first complete solution found.

    ``probe`` enables exhaustive probing before branching (usually a large
    win on hard puzzles, at some cost on easy ones that propagation alone
    cannot finish). ``work_limit`` caps the number of line solves; when it
    is exceeded the result is unsolved and the grid holds whatever was
    deduced before search began.
    """
    budget = _Budget(work_limit)
    grid = [[UNKNOWN] * puzzle.width for _ in range(puzzle.height)]
    found = _search(puzzle, _copy(grid), budget, probe)
    if found is not None:
        return Result(solved=True, grid=found, work=budget.used, nodes=budget.nodes)
    # Report the deductions propagation alone can make, for debugging.
    partial = _copy(grid)
    _propagate(puzzle, partial, _Budget(work_limit))
    return Result(solved=False, grid=partial, work=budget.used, nodes=budget.nodes)


def verify(puzzle: Puzzle, grid: Sequence[Sequence[int]]) -> bool:
    """Check that a complete grid satisfies every clue."""
    if len(grid) != puzzle.height or any(len(r) != puzzle.width for r in grid):
        return False
    if any(c == UNKNOWN for row in grid for c in row):
        return False
    rebuilt = clues_for_bitmap(
        ["".join("#" if c == FILLED else "." for c in row) for row in grid]
    )
    return rebuilt.rows == puzzle.rows and rebuilt.cols == puzzle.cols
