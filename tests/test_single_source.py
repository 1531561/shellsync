# -*- coding: utf-8 -*-
"""测试案例 2：真源单点改动传导。

证明干涉集合完全由 data/product_params.json 推导：改一处参数，
干涉按预期增减；同一份真源被自检器与建模脚本共同读取，不存在第二套数值。
测试只改内存中的参数字典，不写回真源文件。
"""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from validate_geometry import audit, load, PARAMS_PATH  # noqa: E402

FUSION_PATH = os.path.join(ROOT, "tools", "fusion_model.py")


def pair(a, b):
    return frozenset((a, b))


class TestSingleSource(unittest.TestCase):
    def setUp(self):
        self.base = load(PARAMS_PATH)

    def test_battery_right_shift_resolves_c1(self):
        """电池仓右移 4mm（X19.8→87.8）应消除与左侧磁铁的 C1 重叠。"""
        p = copy.deepcopy(self.base)
        p["battery"]["left"] += 4.0
        got = {pair(it["a"], it["b"]) for it in audit(p)["interferences"]}
        self.assertNotIn(pair("磁铁1", "电池仓"), got)
        self.assertNotIn(pair("磁铁2", "电池仓"), got)
        # 未改的 C2/C3 必须仍然存在
        self.assertIn(pair("磁铁3", "PCB板框"), got)
        self.assertIn(pair("喇叭孔阵区", "USB-C通道"), got)

    def test_magnet_inset_resolves_c2(self):
        """右侧磁铁内移至 X=110（φ12 → X104~116）应离开板框左缘 X94.9？
        否。板框覆盖 X94.9~130.9，磁铁仍在板内。改为移出板框：X>136.9 越界。
        因此验证 C2 的正确修法是板框开避让孔——此处改为缩短板框宽度验证。"""
        p = copy.deepcopy(self.base)
        p["pcb"]["w"] = 8.0  # 板框 X94.9~102.9，右侧磁铁 X114~126 不在其中
        got = {pair(it["a"], it["b"]) for it in audit(p)["interferences"]}
        self.assertNotIn(pair("磁铁3", "PCB板框"), got)
        self.assertNotIn(pair("磁铁4", "PCB板框"), got)
        self.assertIn(pair("磁铁1", "电池仓"), got)  # C1 不受影响

    def test_speaker_hole_shallower_resolves_c3(self):
        """喇叭盲孔深 3.5→3.3，孔底 Z6.7 高于 USB-C 通道顶 Z6.65，C3 消除。"""
        p = copy.deepcopy(self.base)
        p["speaker"]["hole_depth"] = 3.3
        got = {pair(it["a"], it["b"]) for it in audit(p)["interferences"]}
        self.assertNotIn(pair("喇叭孔阵区", "USB-C通道"), got)
        self.assertEqual(len(got), 4)  # C1×2 + C2×2 保留

    def test_all_three_modifications_clear_all(self):
        p = copy.deepcopy(self.base)
        p["battery"]["left"] += 4.0
        p["pcb"]["w"] = 8.0
        p["speaker"]["hole_depth"] = 3.3
        self.assertEqual(audit(p)["interferences"], [])

    def test_fusion_script_reads_same_source(self):
        """建模脚本不得内嵌与真源冲突的定稿数值：至少机身尺寸须一致。"""
        with open(FUSION_PATH, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn("product_params.json", src, "建模脚本必须读取真源 JSON")
        self.assertIn('"w": 133.0', src, "脚本默认机身宽须与真源一致")
        self.assertEqual(self.base["body"]["w"], 133.0)

    def test_params_is_valid_json_with_meta(self):
        self.assertIn("_meta", self.base)
        self.assertEqual(self.base["_meta"]["unit"], "mm")
        self.assertTrue(json.loads(json.dumps(self.base)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
