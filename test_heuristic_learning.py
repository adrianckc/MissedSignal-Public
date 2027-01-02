"""Candidate-only regression: frozen evidence and the correct decision to reject."""
from pathlib import Path
import subprocess
import sys
import unittest

LAB = Path(__file__).resolve().parent / "experiments" / "heuristic-learning"


class FrozenHeuristicEvidence(unittest.TestCase):
    def test_replay_and_gate(self):
        for split in ("development", "holdout", "legacy"):
            with self.subTest(split=split):
                subprocess.run([sys.executable, str(LAB / "compare.py"), split, "--verify"],
                               check=True)
        subprocess.run([sys.executable, str(LAB / "gate.py"), "--verify"], check=True)
