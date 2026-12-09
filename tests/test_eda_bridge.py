# -*- coding: utf-8 -*-
"""测试案例 4：嘉立创EDA 板框桥接（离线可运行部分）。

不依赖 EDA 客户端即可验证：真源→板框图元的坐标换算、mil 口径、
以及已生成样例工程中板框数据与真源的一致性。
在线全流程（需 EDA）由 tools/jlceda_bridge.py 提供，见 docs/eda_probe.md。
"""
import json
import os
import unittest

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
        with open(SAMPLE, encoding="utf-8") as f:
            lines = f.read().splitlines()
        polys = [ln for ln in lines if '"type":"POLY"' in ln]
        self.assertTrue(polys, "样例工程应含 POLY 板框图元")
        payload = json.loads(polys[0].split("||", 1)[1])
        self.assertEqual(payload["layerId"], 11, "板框层须为 BOARD_OUTLINE=11")
        path = payload["path"]
        self.assertEqual(path[0], "R")
        # 还原为 mm，与真源一致（落盘保留 4 位小数，容差 0.01mm）
        self.assertAlmostEqual(path[3] / MM_TO_MIL, self.p["pcb"]["w"], places=2)
        self.assertAlmostEqual(path[4] / MM_TO_MIL, self.p["pcb"]["h"], places=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
