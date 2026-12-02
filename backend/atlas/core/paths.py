"""Filesystem locations every module shares: the repository root, its runtime folder and bundled data."""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
RUNTIME = ROOT / ".runtime"
DATA = PACKAGE / "data"
