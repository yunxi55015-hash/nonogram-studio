"""Nonogram Studio: images -> unique-solution nonogram puzzles."""

from .generate import (
    Generated,
    count_solutions,
    generate_from_bitmap,
    generate_from_gray,
    make_unique,
    rate_difficulty,
)
from .solver import Puzzle, parse_puzzle, solve, verify

__version__ = "1.0.0"
__all__ = [
    "Generated", "Puzzle", "count_solutions", "generate_from_bitmap",
    "generate_from_gray", "make_unique", "parse_puzzle",
    "rate_difficulty", "solve", "verify",
]
