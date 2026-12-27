"""Create an isolated EDA test project from a verified copy of the sample."""
import argparse
import json
import shutil
from pathlib import Path
from uuid import uuid4

from . import jlceda_bridge as bridge
from .track_guard import guard, TrackConflict
from .keepouts import ROOT, load, preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--layer", type=int, choices=(1, 2), default=1)
    layer = parser.parse_args().layer
    params = load()
    sample = ROOT / "build" / ("ShellSyncTest_" + uuid4().hex[:10])
    shutil.copytree(ROOT / "examples/fridge_board", sample)
    print(sample.name, flush=True)
    board = sample / "pcb/PCB1.epcb2"
    files = list(board.parent.glob("*.epcb2"))
    pcb, = [json.loads(body)["uuid"] for _, header, body in records([board])
            if header["type"] == "DOCHEAD"]
    zones = preview(board, params)["regions"]
    params["magnet"]["right_x"] = 119.0
    moved = preview(board, params)["regions"]
    if not zones:
        raise ValueError("No regions to test")
    index = sample / "fridge_board.eprj3"
    session = bridge.run_cli("open", "--path", str(index), "--headless", "true")["value"]["sessionId"]
    try:
        fixture = bridge.invoke(session, code_file=str(ROOT / "tools/copper_fixture.js"),
                                args_obj={"layer": layer, "pcb": pcb})
        before = copper_snapshot(board, fixture, layer)
        check_tracks(board, zones, layer)
        ids = []
        for expected in (len(zones), 0):
            report = bridge.invoke(session, code_file=str(ROOT / "tools/write_regions.js"),
                                   args_obj={"layer": layer, "pcb": pcb, "zones": zones, "expectedIds": ids})
            print(report, flush=True)
            if report["created"] != expected or report["count"] != len(zones):
                raise RuntimeError("Unexpected region count")
            if ids and report["ids"] != ids:
                raise RuntimeError("Region IDs changed")
            ids = report["ids"]
    finally:
        bridge.run_cli("session", "close", "--session", session)


    verify(files, ids, zones, layer)
    # Deliberately intersect the GND segment between the two pads.
    unsafe = [dict(zones[0], xyxy_mm=[7, 25, 10, 26]), *zones[1:]]
    original = board.read_bytes()
    try:
        safe_plan(board, files, ids, zones, unsafe, layer)
    except TrackConflict as conflict:
        print(conflict, flush=True)
    else:
        raise RuntimeError("Expected a trace conflict")
    if original != board.read_bytes():
        raise RuntimeError("Rejected change modified PCB")
    changes = safe_plan(board, files, ids, zones, moved, layer)
    if before != copper_snapshot(board, fixture, layer):
        raise ValueError("Copper changed during initial region creation")
    baseline = protected(files, ids)
    index, = files[0].parent.parent.glob("*.eprj3")
    session = bridge.run_cli("open", "--path", str(index), "--headless", "true")["value"]["sessionId"]
    try:
        report = bridge.invoke(session, code_file=str(ROOT / "tools/update_regions.js"),
                               args_obj={"layer": layer, "pcb": pcb,
                                         "changes": changes, "ids": ids})
        print(report, flush=True)
        if report["ids"] != ids:
            raise ValueError("Unexpected region IDs after update")
    finally:
        bridge.run_cli("session", "close", "--session", session)
    verify(files, ids, moved, layer)
    if before != copper_snapshot(board, fixture, layer) or baseline != protected(files, ids):
        raise ValueError("Other PCB primitives changed")
    scene = {"unit": "mm", "origin": "pcb_lower_left", "layer": layer,
             "size": [params["pcb"]["w"], params["pcb"]["h"]],
             "before": zones, "after": moved, "rejected": unsafe,
             "tracks": [{k: row[k] * .0254 for k in ("startX", "startY", "endX", "endY", "width")}
                        for (kind, _), row in before.items() if kind == "LINE"]}
    (sample / "scene.json").write_text(json.dumps(scene, indent=2), encoding="utf8")
    print("Reopened project and verified moved regions")


def records(files):
    for file in files:
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                header, body = line.split("||", 1)
                yield file.name, json.loads(header), body.rstrip("|")


def copper_snapshot(board, fixture, layer=1):
    expected = {"PAD": 2, "LINE": 1, "POUR": 1}
    if {k: len(v) for k, v in fixture.items()} != expected:
        raise ValueError("Incomplete test fixture")
    wanted = {(kind, uid) for kind, values in fixture.items() for uid in values}
    if len(wanted) != 4:
        raise ValueError("Duplicate fixture ID")
    snapshot = {}
    for _, header, body in records([board]):
        key = (header["type"], header.get("id"))
        if key not in wanted:
            continue
        data = json.loads(body)
        if key in snapshot or data.get("netName") != "GND" or data.get("layerId") != layer:
            raise ValueError("Unexpected copper state")
        snapshot[key] = data
    if snapshot.keys() != wanted:
        raise ValueError("Missing saved copper")
    return snapshot


def protected(files, ids):
    return sorted((name, h["type"], h.get("id", ""), body)
                  for name, h, body in records(files)
                  if h["type"] in {"POLY", "LINE", "ARC", "POUR", "VIA", "PAD", "COMPONENT"}
                  or (h["type"] == "REGION" and h["id"] not in ids))


def check_tracks(board, zones, layer=1):
    tracks = ((h["id"], json.loads(body)) for _, h, body in records([board])
              if h["type"] == "LINE")
    guard(tracks, zones, layer)


def safe_plan(board, files, ids, old, new, layer=1):
    check_tracks(board, new, layer)
    return plan(files, ids, old, new, layer)


def plan(files, ids, old, new, layer=1):
    verify(files, ids, old, layer)
    targets = {z["magnet"]: z["xyxy_mm"] for z in new}
    if len(targets) != len(new) or set(targets) != {z["magnet"] for z in old}:
        raise ValueError("Adding or removing magnets requires review")
    changes = []
    for _, header, body in records(files):
        if header["type"] != "REGION":
            continue
        r = json.loads(body)
        if r.get("locked"):
            raise ValueError("Locked region")
        x,y,w,h = [v * .0254 for v in r["path"][0][1:5]]
        box = [x,y,x+w,y+h]
        matches = [z for z in old if max(abs(a-b) for a,b in zip(box,z["xyxy_mm"])) < .0001]
        if len(matches) != 1:
            raise ValueError("Ambiguous or edited region")
        source = matches[0]
        target = targets[source["magnet"]]
        if target != source["xyxy_mm"]:
            changes.append({"id": header["id"], "box": target})
    return changes


def verify(files, ids, zones, layer=1):
    regions = []
    for file in files:
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            header, body = line.split("||", 1)
            meta = json.loads(header)
            if meta["type"] == "REGION":
                regions.append((meta["id"], json.loads(body.rstrip("|"))))
    if sorted(k for k, _ in regions) != ids or len(regions) != len(zones):
        raise ValueError("Saved IDs differ")
    for zone in zones:
        x, y, X, Y = zone["xyxy_mm"]
        target = [x, y, X-x, Y-y]
        for item in regions:
            r = item[1]
            if (r["layerId"] != layer or r["regionType"] != "PROHIBIT"
                    or set(r["prohibitType"]) != {"TRACK", "COMPONENT"}):
                raise ValueError("Saved rules differ")
            rect, = r["path"]
            if (rect[0] == "R" and rect[5:] == [0, 0]
                    and all(abs(a * .0254 - b) <= .01 for a,b in zip(rect[1:5], target))):
                regions.remove(item)
                break
        else:
            raise ValueError("Saved rectangle differs")


if __name__ == "__main__":
    main()
