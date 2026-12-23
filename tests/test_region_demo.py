import json
import tempfile
import unittest
from pathlib import Path

from tools.region_demo import verify


class RegionTest(unittest.TestCase):
    def test_saved_protection(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "sample.epcb2"
            region = dict(layerId=1, regionType="PROHIBIT", prohibitType=["TRACK","COMPONENT"],
                          path=[["R",0,0,100,100,0,0]])
            for changes in ({}, {"layerId":2}, {"prohibitType":["TRACK"]},
                            {"path":[["R",1,0,100,100,0,0]]}):
                line = '{"type":"REGION","id":"A"}||' + json.dumps({**region, **changes}) + "|"
                path.write_text(line, encoding="utf8")
                args = ([path], ["A"], [{"xyxy_mm":[0,0,2.54,2.54]}])
                if changes:
                    self.assertRaises(ValueError, verify, *args)
                else:
                    verify(*args)
                    self.assertRaises(ValueError, verify, [path], ["B"], args[2])

    def test_incremental_plan(self):
        from tools.region_demo import plan, protected
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "copy.epcb2"
            old = [{"magnet": 3, "xyxy_mm": [0, 0, 2.54, 2.54]}]
            new = [{"magnet": 3, "xyxy_mm": [1, 0, 3.54, 2.54]}]
            region = dict(layerId=1, regionType="PROHIBIT", prohibitType=["TRACK","COMPONENT"],
                          path=[["R",0,0,100,100,0,0]])
            def save():
                path.write_text('{"type":"LINE","id":"L"}||{}|\n' +
                                '{"type":"REGION","id":"A"}||' + json.dumps(region))
            save()
            self.assertEqual(plan([path], ["A"], old, old), [])
            self.assertEqual(plan([path], ["A"], old, new), [{"id":"A","box":new[0]["xyxy_mm"]}])
            self.assertEqual(len(protected([path], ["A"])), 1)
            self.assertRaises(ValueError, plan, [path], ["A"], old, [])
            region["locked"] = True
            save()
            self.assertRaises(ValueError, plan, [path], ["A"], old, new)
            region["locked"] = False
            region["path"][0][1] = 0.1
            save()
            self.assertRaises(ValueError, plan, [path], ["A"], old, new)
