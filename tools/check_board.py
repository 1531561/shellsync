"""Read one unrotated, square-corner board outline from a saved EDA PCB."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_frame(path):
    frames = []
    with Path(path).open(encoding="utf-8-sig") as src:
        for line in src:
            if not line.strip():
                continue
            header, payload = line.split("||", 1)
            if json.loads(header).get("type") != "POLY":
                continue
            poly = json.loads(payload)
            if poly.get("layerId") == 11:
                frames.append(poly.get("path"))
    if len(frames) != 1:
        raise ValueError(f"第 11 层应有一个 POLY，实际 {len(frames)} 个")
    rect = frames[0]
    if (not isinstance(rect, list) or len(rect) != 7 or rect[0] != "R"
            or rect[5:] != [0, 0]
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in rect[1:])
            or min(rect[3:5]) <= 0):
        raise ValueError("仅支持有效的轴对齐直角矩形板框")
    return [v * 0.0254 for v in rect[1:5]]


def compare(path, pcb):
    x, y, w, h = read_frame(path)
    # Bridge writes local coordinates. Housing translation cancels on both sides.
    errors = [x, y, x + w - pcb["w"], y + h - pcb["h"]]
    worst = max(map(abs, errors))
    return {"origin_mm": [x, y], "size_mm": [w, h], "edge_errors_mm": errors,
            "max_error_mm": worst, "passed": worst <= 0.01 + 1e-10}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?",
                        default=ROOT / "examples/fridge_board/pcb/PCB1.epcb2")
    parser.add_argument("--params", type=Path, default=ROOT / "data/product_params.json")
    args = parser.parse_args()
    try:
        result = compare(args.file, json.loads(args.params.read_text(encoding="utf8"))["pcb"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
