# -*- coding: utf-8 -*-
"""测试案例 4：嘉立创EDA 板框桥接（离线可运行部分）。

不依赖 EDA 客户端即可验证：真源→板框图元的坐标换算、mil 口径、
以及已生成样例工程中板框数据与真源的一致性。
在线全流程（需 EDA）由 tools/jlceda_bridge.py 提供，见 docs/eda_probe.md。
"""
import json
import os
import unittest
import tempfile
from pathlib import Path
from tools.check_board import compare

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MM_TO_MIL = 1000.0 / 25.4
SAMPLE = os.path.join(ROOT, "examples", "fridge_board", "pcb", "PCB1.epcb2")


class TestEdaBridge(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "data", "product_params.json"), encoding="utf-8") as f:
            self.p = json.load(f)

    def test_mm_to_mil_conversion(self):
        pcb = self.p["pcb"]
        w_mil = pcb["w"] * MM_TO_MIL
        h_mil = pcb["h"] * MM_TO_MIL
        self.assertAlmostEqual(w_mil, 1417.3228, places=3)
        self.assertAlmostEqual(h_mil, 2834.6457, places=3)

    def test_sample_project_exists(self):
        self.assertTrue(os.path.exists(SAMPLE), "样例工程应含 PCB1.epcb2")

    def test_sample_frame_matches_truth(self):
        self.assertTrue(compare(SAMPLE, self.p["pcb"])["passed"])

    def check_copy(self, layers, dx=0, width=36):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "board.epcb2"
            rect = ["R", dx * MM_TO_MIL, 0, width * MM_TO_MIL, 72 * MM_TO_MIL, 0, 0]
            copy.write_text("\n".join(
                '{"type":"POLY"}||' + json.dumps({"layerId": layer, "path": rect})
                for layer in layers), encoding="utf8")
            return compare(copy, self.p["pcb"])

    def test_other_layer_first(self):
        self.assertTrue(self.check_copy([1, 11])["passed"])

    def test_duplicate_or_missing(self):
        for layers in ([11, 11], [1]):
            with self.assertRaises(ValueError):
                self.check_copy(layers)

    def test_origin_tolerance(self):
        self.assertTrue(self.check_copy([11], dx=0.01)["passed"])
        self.assertFalse(self.check_copy([11], dx=-0.011)["passed"])

    def test_accumulated_edge_error(self):
        self.assertFalse(self.check_copy([11], dx=0.008, width=36.008)["passed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
