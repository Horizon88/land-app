"""Offline checks: python scripts/check_private_islands.py (runs tests/test_private_islands.py)"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_private_islands import *  # noqa: E402,F401,F403

if __name__ == "__main__":
    unittest.main()
