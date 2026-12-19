import shutil
import tempfile
import unittest
from pathlib import Path

from tools.keepouts import ROOT, load, preview


class Keepouts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        project = Path(folder.name) / "copy"
        shutil.copytree(ROOT / "examples/fridge_board", project)
        self.board = project / "pcb/PCB1.epcb2"
        self.params = load()

    def test_repeat_read_only(self):
        before = self.board.read_bytes()
        result = preview(self.board, self.params)
        self.assertEqual(result["regions"], [
            {"magnet": 3, "xyxy_mm": [18.6, 3.5, 31.6, 16.5]},
            {"magnet": 4, "xyxy_mm": [18.6, 55.5, 31.6, 68.5]}])
        self.assertEqual(result, preview(self.board, self.params))
        self.assertEqual(before, self.board.read_bytes())

    def test_tangent_and_clip(self):
        self.params["magnet"].update(left_x=13, right_x=88.4, edge=7.5)
        self.assertEqual(preview(self.board, self.params)["regions"], [])
        zones = preview(self.board, self.params, 0.6)["regions"]
        self.assertEqual(zones[0]["xyxy_mm"], [0, 0, 0.1, 11.1])

    def test_corner_miss(self):
        self.params["magnet"].update(right_x=89, edge=0)
        self.assertEqual(preview(self.board, self.params)["regions"], [])

    def test_stale_board(self):
        self.params["pcb"]["w"] += 1
        with self.assertRaises(ValueError):
            preview(self.board, self.params)

    def test_invalid_gap(self):
        for gap in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                preview(self.board, self.params, gap)
