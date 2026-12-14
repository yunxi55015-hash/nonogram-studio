# Nonogram Studio

Turn any image into a playable **nonogram (picross)** puzzle with a
**mathematically guaranteed unique solution** — in the browser, or from
the command line.

Most picture-to-picross converters have a dirty secret: the puzzle they
produce often has *several* solutions, so a player can solve it
"correctly" and still not get your picture. Nonogram Studio proves
uniqueness with an exact solver, and if your picture is ambiguous it
repairs it by flipping the fewest cells it can until exactly one
solution remains — then tells you how many cells it changed.

<!-- TODO: screenshots (web app: create → play) -->

## Web app

Open [`index.html`](index.html) in any modern browser (or host it on
GitHub Pages / any static host). No build step, no dependencies, no
uploads — images are processed locally.

- **Create** from an uploaded/dropped image, emoji presets, or a
  pixel drawing canvas
- Grid 5×5 to 30×30, threshold slider, Floyd–Steinberg dithering for
  photos, invert
- **Play** right away: fill/mark modes, drag painting, right-click to
  mark, keyboard controls (arrows + `Space`/`X`), timer, mistake check
- **Share** via a URL hash (the puzzle is encoded in the link),
  export JSON / plain text / PNG

## Python CLI

Standard library only (Pillow optional, for PNG/JPEG input):

```bash
python -m nonogram_studio photo.pgm --size 15
python -m nonogram_studio logo.png --width 20 --height 12 --dither -o puzzle.json
python -m nonogram_studio drawing.txt --format text   # '#'/'.' bitmap input
pip install .            # provides the `nonogram-studio` command
pip install ".[pillow]"  # + PNG/JPEG/etc. support
```

Output JSON includes clues, the solution bitmap, `unique: true`,
repair-flip count, and a difficulty rating. Exit code is non-zero on
unreadable input. See [`examples/`](examples/) for generated puzzles.

As a library:

```python
from nonogram_studio import generate_from_gray, count_solutions

gen = generate_from_gray(gray_rows, width=15, height=15, dither=True)
print(gen.puzzle.rows, gen.difficulty, len(gen.flips))
assert count_solutions(gen.puzzle, limit=2)[0] == 1
```

## How uniqueness verification works

1. **Exact line solving.** For each row/column, a forward/backward
   dynamic program over the clue blocks determines which cells are
   filled in *all* placements consistent with the clue, empty in all,
   or still ambiguous. No single-line deduction is ever missed.
2. **Propagation.** Lines are re-solved whenever a crossing line
   changes, to a fixed point.
3. **Counting.** Depth-first branching on the most-constrained unknown
   cell enumerates solutions, stopping at two. Finding exactly one is
   a proof of uniqueness; finding two exhibits a concrete alternative.
4. **Repair.** If an alternative exists, flip one cell where it
   differs from your picture and repeat. Each flip is a one-cell
   change to the artwork; typical pictures need 0–3 flips.

Difficulty is rated by machinery required: propagation-only = easy,
probing/search = medium/hard.

## Tests

```bash
python tests/test_studio.py   # 8 tests, no pytest required
```

## 中文说明

Nonogram Studio 把任意图片变成可玩的数织（picross）谜题，并**保证
解唯一**：用精确求解器（线索块动态规划 + 深度优先搜索）数解的个数，
数到第二个就停——只有一个解即是证明。如果图片本身会产生歧义，
它会以最少的格子翻转自动修复，并告诉你改了几格。

- 网页版：直接打开 `index.html`，支持上传图片、表情预设、手绘，
  5–30 格、阈值、抖动、反色；可直接游玩（填色/标记/计时/查错），
  可分享链接、导出 JSON/文本/PNG。图片只在本地处理。
- 命令行：`python -m nonogram_studio 图片.pgm --size 15`
  （PNG/JPEG 需 `pip install pillow`），输出带难度评级的 JSON。
- 测试：`python tests/test_studio.py`

## License

MIT © xike. The solver core is shared with the companion
nonogram-solver
project.
