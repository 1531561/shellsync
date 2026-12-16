import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import runpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mcp_server import tool_simulate_fix
from proposal import propose
from validate_geometry import load, magnet_centers


class TestProposal(unittest.TestCase):
    def test_preserve(self):
        base = load()
        fixed = propose(base)
        self.assertEqual(base, load())
        for key in ("pcb", "battery", "body", "display", "usbc"):
            for field, value in base[key].items():
                if not field.startswith("_"):
                    self.assertEqual(fixed[key][field], value)
        self.assertEqual(magnet_centers(fixed), [(13,7.5),(13,70.5),(88.4,7.5),(88.4,70.5)])
        self.assertAlmostEqual(fixed["speaker"]["hole_depth"], 3.05)

    def test_reject_shrink(self):
        with self.assertRaises(ValueError):
            tool_simulate_fix({"patch": {"pcb": {"w": 8}}})

    def test_clearance_limit(self):
        with self.assertRaises(ValueError):
            propose(load(), usb_gap=0.5)

    def test_preview(self):
        patch_data = {"magnet": {"edge": 7.5, "right_x": 88.4},
                      "speaker": {"hole_depth": 3.05}}
        result = tool_simulate_fix({"patch": patch_data})
        self.assertEqual(result["after"], {"interference_count": 0, "out_of_bounds_count": 0})

    def test_fusion_source(self):
        with patch.dict(sys.modules, {k: MagicMock() for k in ("adsk","adsk.core","adsk.fusion")}):
            mod = runpy.run_path(str(ROOT / "tools/fusion_model.py"))
            params, path = mod["load_params"]()
        self.assertEqual(Path(path), ROOT / "data/product_params.json")
        self.assertEqual(params["display"], load()["display"])
