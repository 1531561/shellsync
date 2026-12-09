# -*- coding: utf-8 -*-
"""测试案例 1：C1/C2/C3 冲突基线回归。

验证冻结真源（冰箱贴 Rev.G）下，自检器恰好检出 5 处已知干涉，
且每一处的参与特征与三轴重叠量符合工程记录。
任何一处漏报或多报，都说明几何推导或真源被意外改动。
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from validate_geometry import audit, load, PARAMS_PATH  # noqa: E402


def pair(a, b):
    return frozenset((a, b))


class TestConflictBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = audit(load(PARAMS_PATH))

    def test_exactly_five_interferences(self):
        self.assertEqual(len(self.result["interferences"]), 5,
                         "冻结真源应检出 5 处干涉，实际 %d" % len(self.result["interferences"]))

    def test_no_out_of_bounds(self):
        self.assertEqual(self.result["out_of_bounds"], [], "全部特征应在机身包络内")

    def test_expected_pairs_detected(self):
        got = {pair(it["a"], it["b"]) for it in self.result["interferences"]}
        expected = {
            pair("磁铁1", "电池仓"),   # C1
            pair("磁铁2", "电池仓"),   # C1
            pair("磁铁3", "PCB板框"),  # C2
            pair("磁铁4", "PCB板框"),  # C2
            pair("喇叭孔阵区", "USB-C通道"),  # C3
        }
        self.assertEqual(got, expected, "干涉对与基线不符：缺 %s / 多 %s"
                         % (expected - got, got - expected))

    def test_overlap_magnitudes(self):
        idx = {pair(it["a"], it["b"]): it for it in self.result["interferences"]}
        c1 = idx[pair("磁铁1", "电池仓")]
        self.assertAlmostEqual(c1["ox"], 3.2, places=2)  # C1 横向重叠 3.2
        self.assertAlmostEqual(c1["oy"], 5.0, places=2)  # C1 纵向重叠 5.0
        c2 = idx[pair("磁铁3", "PCB板框")]
        self.assertAlmostEqual(c2["ox"], 12.0, places=2)  # C2 φ12 磁铁整圆落入板框
        self.assertAlmostEqual(c2["oz"], 1.6, places=2)   # 板厚 1.6
        c3 = idx[pair("喇叭孔阵区", "USB-C通道")]
        self.assertAlmostEqual(c3["oz"], 0.15, places=2)  # C3 Z 向交叠 0.15

    def test_intended_overlaps_excluded(self):
        got = {pair(it["a"], it["b"]) for it in self.result["interferences"]}
        self.assertNotIn(pair("旋钮", "导光环"), got, "旋钮与导光环是设计意图重叠")
        self.assertNotIn(pair("喇叭孔阵区", "喇叭腔"), got, "喇叭孔与腔体是设计意图重叠")


if __name__ == "__main__":
    unittest.main(verbosity=2)
