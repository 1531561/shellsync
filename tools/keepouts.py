"""Read-only Rev.G magnet keepout preview. Run with python -m tools.keepouts."""
import argparse
import json
import math
from pathlib import Path

from .check_board import ROOT, compare
from .validate_geometry import load, magnet_centers


def preview(board, params, gap=0.5):
    pcb = params["pcb"]
    diameter = params["magnet"]["d"]
    if not math.isfinite(gap) or gap < 0 or not math.isfinite(diameter) or diameter <= 0:
        raise ValueError("间隙须为非负有限数，磁铁直径须为正有限数")
    if not compare(board, pcb)["passed"]:
        raise ValueError("板框与参数不一致，停止生成预览")
    radius = diameter / 2 + gap
    regions = []
    for number, (mx, my) in enumerate(magnet_centers(params), 1):
        x, y = mx - pcb["x"], my - pcb["y"]
        w, h = pcb["w"], pcb["h"]
        if not all(math.isfinite(v) for v in (x, y, w, h, radius)):
            raise ValueError("无效几何参数")
        # Reject corner near-misses before clipping the conservative rectangle.
        distance = math.hypot(max(-x, x-w, 0), max(-y, y-h, 0))
        if distance >= radius - 1e-9:
            continue
        bounds = [max(0, x-radius), max(0, y-radius), min(w, x+radius), min(h, y+radius)]
        regions.append({"magnet": number, "xyxy_mm": [round(v, 6) for v in bounds]})
    return {"preview_only": True, "gap_mm": gap, "regions": regions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path, nargs="?",
                        default=ROOT / "examples/fridge_board/pcb/PCB1.epcb2")
    parser.add_argument("--params", type=Path, default=ROOT / "data/product_params.json")
    parser.add_argument("--gap", type=float, default=0.5)
    args = parser.parse_args()
    try:
        print(json.dumps(preview(args.board, load(args.params), args.gap), indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
