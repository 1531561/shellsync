"""Create an isolated EDA test project from a verified copy of the sample."""
import json
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

from . import jlceda_bridge as bridge
from .keepouts import ROOT, load, preview


def main():
    params = load()
    with tempfile.TemporaryDirectory() as temp:
        sample = Path(temp) / "sample"
        shutil.copytree(ROOT / "examples/fridge_board", sample)
        zones = preview(sample / "pcb/PCB1.epcb2", params)["regions"]
        params["magnet"]["right_x"] = 119.0
        moved = preview(sample / "pcb/PCB1.epcb2", params)["regions"]
    if not zones:
        raise ValueError("No regions to test")
    name = "ShellSyncTest_" + uuid4().hex[:10]
    print(name, flush=True)
    session = bridge.run_cli("open", "--headless", "true")["value"]["sessionId"]
    try:
        uid = bridge.create_project(session, name, name)
        frame = bridge.draw_frame(session, uid, params["pcb"]["w"], params["pcb"]["h"])
        ids = []
        for expected in (len(zones), 0):
            report = bridge.invoke(session, code_file=str(ROOT / "tools/write_regions.js"),
                                   args_obj={"pcb": frame["pcbUuid"], "zones": zones, "expectedIds": ids})
            print(report, flush=True)
            if report["created"] != expected or report["count"] != len(zones):
                raise RuntimeError("Unexpected region count")
            if ids and report["ids"] != ids:
                raise RuntimeError("Region IDs changed")
            ids = report["ids"]
    finally:
        bridge.run_cli("session", "close", "--session", session)


    files = list(Path(bridge.PROJECTS_DIR).glob(f"*{name}*/pcb/*.epcb2"))
    verify(files, ids, zones)
    changes = plan(files, ids, zones, moved)
    before = protected(files, ids)
    index, = files[0].parent.parent.glob("*.eprj3")
    session = bridge.run_cli("open", "--path", str(index), "--headless", "true")["value"]["sessionId"]
    try:
        report = bridge.invoke(session, code_file=str(ROOT / "tools/update_regions.js"),
                               args_obj={"pcb": frame["pcbUuid"],
                                         "changes": changes, "ids": ids})
        print(report, flush=True)
        if report["ids"] != ids:
            raise ValueError("Unexpected region IDs after update")
    finally:
        bridge.run_cli("session", "close", "--session", session)
    verify(files, ids, moved)
    if before != protected(files, ids):
        raise ValueError("Other PCB primitives changed")
    print("Reopened project and verified moved regions")


def records(files):
    for file in files:
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                header, body = line.split("||", 1)
                yield file.name, json.loads(header), body.rstrip("|")


def protected(files, ids):
    return sorted((name, h["type"], h.get("id", ""), body)
                  for name, h, body in records(files)
                  if h["type"] in {"POLY", "LINE", "ARC", "POUR", "VIA", "PAD", "COMPONENT"}
                  or (h["type"] == "REGION" and h["id"] not in ids))


def plan(files, ids, old, new):
    verify(files, ids, old)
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


def verify(files, ids, zones):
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
            if (r["layerId"] != 1 or r["regionType"] != "PROHIBIT"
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
