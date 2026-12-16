# -*- coding: utf-8 -*-
"""测试案例 3：端到端修复闭环 + 幂等性。

模拟完整工作流：读入真源 → 检出冲突 → 应用修复参数 → 重新审计 →
导出修复后真源 → 再次读入审计，验证结果一致且不漂移。
这是 README 中"改 JSON → 离线复算 → 冲突数由 5 降为 0"案例的可运行内核。
"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from validate_geometry import audit, load, PARAMS_PATH  # noqa: E402


from proposal import propose as apply_fix


class TestEndToEnd(unittest.TestCase):
    def test_full_loop(self):
        # Step 1: 读真源并审计
        original = load(PARAMS_PATH)
        before = audit(original)
        self.assertEqual(len(before["interferences"]), 5, "起点应为 5 处干涉")

        # Step 2: 应用修复
        fixed = apply_fix(original)
        self.assertEqual(original["battery"]["left"], 15.8, "修复不得修改入参真源")

        # Step 3: 重新审计
        after = audit(fixed)
        self.assertEqual(len(after["interferences"]), 0, "修复后应无干涉")
        self.assertEqual(after["out_of_bounds"], [], "修复后不应引入越界")

        # Step 4: 导出修复后真源，模拟写回后下游重新读取
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "product_params_fixed.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(fixed, f, ensure_ascii=False, indent=2)
            reloaded = load(out)
            again = audit(reloaded)
            self.assertEqual(len(again["interferences"]), 0)

            # Step 5: 幂等性——同一真源重复审计结果逐项一致
            third = audit(load(out))
            self.assertEqual(again["interferences"], third["interferences"])
            self.assertEqual(again["features"], third["features"])

    def test_fix_preserves_locked_display_geometry(self):
        """修复不得触碰已决策的显示区（C4）：显示区仍为 X8~92 / Y10~74。"""
        original = load(PARAMS_PATH)
        fixed = apply_fix(original)
        d = fixed["display"]
        self.assertEqual(d["x"], 8.0)
        self.assertEqual(d["y"], 10.0)
        self.assertEqual(d["aa_w"], 84.0)
        self.assertEqual(d["aa_h"], 64.0)
        self.assertEqual(d["x"] + d["aa_w"], 92.0)
        self.assertEqual(d["y"] + d["aa_h"], 74.0)

    def test_fix_does_not_change_body_envelope(self):
        original = load(PARAMS_PATH)
        fixed = apply_fix(original)
        self.assertEqual(fixed["body"], original["body"], "机身外形属于锁定约束")


if __name__ == "__main__":
    unittest.main(verbosity=2)
