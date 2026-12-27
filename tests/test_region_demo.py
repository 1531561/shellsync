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

    def test_copper_snapshot(self):
        from tools.region_demo import copper_snapshot
        fixture = {"PAD": ["p", "q"], "LINE": ["l"], "POUR": ["c"]}
        with tempfile.TemporaryDirectory() as folder:
            board = Path(folder) / "copy.epcb2"
            lines = [json.dumps({"type": k, "id": uid}) + '||{"layerId":1,"netName":"GND","width":10}'
                     for k, ids in fixture.items() for uid in ids]
            board.write_text("\n".join(lines))
            original = copper_snapshot(board, fixture)
            for i in range(len(lines)):
                board.write_text("\n".join(lines[:i] + lines[i+1:]))
                self.assertRaises(ValueError, copper_snapshot, board, fixture)
                modified = lines.copy()
                modified[i] = modified[i].replace('"width":10', '"width":9')
                board.write_text("\n".join(modified))
                self.assertNotEqual(original, copper_snapshot(board, fixture))
            board.write_text("\n".join(lines + lines[:1]))
            self.assertRaises(ValueError, copper_snapshot, board, fixture)

class TestTrackGuard(unittest.TestCase):
    def setUp(self):
        self.trace = dict(startX=0, startY=100, endX=200, endY=100, width=10, layerId=1)
        self.box = [1, 2.667, 2, 3]

    def test_contact_including_width(self):
        from tools.track_guard import intersects
        self.assertTrue(intersects(self.trace, self.box))
        self.assertFalse(intersects(self.trace, [1, 2.668, 2, 3]))

    def test_diagonal_and_vertical(self):
        from tools.track_guard import intersects
        self.assertFalse(intersects(dict(self.trace, startY=0, endY=200), self.box))
        self.assertTrue(intersects(dict(self.trace, startX=60, endX=60, startY=200, endY=0), self.box))

    def test_layer_filter(self):
        from tools.track_guard import guard, TrackConflict
        zones = [dict(magnet=3, xyxy_mm=self.box)]
        tracks = [("trace", dict(self.trace, layerId=2))]
        guard(tracks, zones)
        with self.assertRaises(TrackConflict):
            guard(tracks, zones, layer=2)

    def test_invalid_width(self):
        from tools.track_guard import intersects
        for w in (0, -1, None, float("nan")):
            self.assertRaises(ValueError, intersects, dict(self.trace, width=w), self.box)
