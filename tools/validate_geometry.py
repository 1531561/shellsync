# -*- coding: utf-8 -*-
"""离线几何自检：读 data/product_params.json，复算特征包围盒，检查越界与干涉。
不依赖 Fusion / 嘉立创 EDA，可在任何 Python 3 下运行。

两种用法：
1. 命令行：python tools/validate_geometry.py （打印报告，退出码=问题数）
2. 作为库：from validate_geometry import build_features, detect_interferences, load
          供测试用例调用，拿到结构化结果。

真源：data/product_params.json。本文件不写回真源，只读取并复算。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PARAMS_PATH = os.path.join(ROOT, "data", "product_params.json")

# 设计意图上的重叠：包围盒相交但实体不相交，不计为冲突
INTENDED = {("旋钮", "导光环"), ("喇叭孔阵区", "喇叭腔")}


def load(path=None):
    with open(path or PARAMS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def box(name, x0, y0, x1, y1, z0, z1):
    return {"n": name, "x0": x0, "x1": x1, "y0": y0, "y1": y1, "z0": z0, "z1": z1}


def overlap(a, b, tol=0.0):
    ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) - tol
    oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]) - tol
    oz = min(a["z1"], b["z1"]) - max(a["z0"], b["z0"]) - tol
    return ox, oy, oz


def build_features(p):
    """由真源参数构建全部特征的包围盒（mm）。仅几何推导，不修改 p。"""
    B, D, K = p["body"], p["display"], p["knob"]
    S, M, U = p["speaker"], p["mic"], p["usbc"]
    G, BAT, PCB = p["magnet"], p["battery"], p["pcb"]
    W, H, T = B["w"], B["h"], B["t"]

    feats = []
    feats.append(box("屏幕凹槽", D["x"], D["y"], D["x"] + D["aa_w"],
                     D["y"] + D["aa_h"], T - D["pocket_depth"], T))
    feats.append(box("旋钮", K["cx"] - K["d"] / 2, K["cy"] - K["d"] / 2,
                     K["cx"] + K["d"] / 2, K["cy"] + K["d"] / 2,
                     T, T + K["protrude"]))
    feats.append(box("导光环", K["cx"] - K["ring_d"] / 2, K["cy"] - K["ring_d"] / 2,
                     K["cx"] + K["ring_d"] / 2, K["cy"] + K["ring_d"] / 2,
                     T, T + K["ring_protrude"]))
    for i, (mx, my) in enumerate([(G["edge"], G["edge"]),
                                  (G["edge"], H - G["edge"]),
                                  (W - G["edge"], G["edge"]),
                                  (W - G["edge"], H - G["edge"])]):
        feats.append(box("磁铁%d" % (i + 1), mx - G["d"] / 2, my - G["d"] / 2,
                         mx + G["d"] / 2, my + G["d"] / 2, 0, G["depth"]))
    feats.append(box("喇叭孔阵区", S["cx"] - S["span"] / 2 - S["hole_d"] / 2,
                     S["mid_y"] - S["pitch_y"] - S["hole_d"] / 2,
                     S["cx"] + S["span"] / 2 + S["hole_d"] / 2,
                     S["mid_y"] + S["pitch_y"] + S["hole_d"] / 2,
                     T - S["hole_depth"], T))
    feats.append(box("喇叭腔", S["cx"] - S["body_w"] / 2, S["body_bottom"],
                     S["cx"] + S["body_w"] / 2, S["body_bottom"] + S["body_h"],
                     T - S["body_t"], T))
    feats.append(box("USB-C通道", U["cx"] - U["w"] / 2, 0,
                     U["cx"] + U["w"] / 2, U["tunnel_depth"],
                     (T - U["h"]) / 2, (T + U["h"]) / 2))
    feats.append(box("麦克风孔阵", M["cx"] - (M["count"] - 1) / 2 * M["pitch"] - M["hole_d"] / 2,
                     H - M["depth"], M["cx"] + (M["count"] - 1) / 2 * M["pitch"] + M["hole_d"] / 2,
                     H, T / 2 - M["hole_d"] / 2, T / 2 + M["hole_d"] / 2))
    feats.append(box("电池仓", BAT["left"], BAT["y_center"] - BAT["h"] / 2,
                     BAT["left"] + BAT["w"], BAT["y_center"] + BAT["h"] / 2,
                     0, BAT["t"]))
    feats.append(box("PCB板框", PCB["x"], PCB["y"], PCB["x"] + PCB["w"],
                     PCB["y"] + PCB["h"], 0, 1.6))
    return feats


def detect_interferences(feats):
    """返回干涉列表，每项含双方名称与三轴重叠量。"""
    issues = []
    for i in range(len(feats)):
        for j in range(i + 1, len(feats)):
            a, b = feats[i], feats[j]
            if (a["n"], b["n"]) in INTENDED or (b["n"], a["n"]) in INTENDED:
                continue
            ox, oy, oz = overlap(a, b)
            if ox > 0.05 and oy > 0.05 and oz > 0.05:
                issues.append({"a": a["n"], "b": b["n"],
                               "ox": ox, "oy": oy, "oz": oz})
    return issues


def detect_out_of_bounds(feats, p):
    """返回越界特征列表。"""
    B, K = p["body"], p["knob"]
    W, H, T = B["w"], B["h"], B["t"]
    bad = []
    for f in feats:
        msgs = []
        if f["x0"] < -0.01 or f["x1"] > W + 0.01:
            msgs.append("X 越界")
        if f["y0"] < -0.01 or f["y1"] > H + 0.01:
            msgs.append("Y 越界")
        if f["z0"] < -0.01:
            msgs.append("Z 负向越界")
        if f["z1"] > T + K["protrude"] + 0.01:
            msgs.append("Z 超出旋钮高度")
        if msgs:
            bad.append({"n": f["n"], "msgs": msgs})
    return bad


def audit(p):
    """对一组参数做完整审计，返回结构化结果。测试与命令行共用。"""
    feats = build_features(p)
    return {
        "features": feats,
        "interferences": detect_interferences(feats),
        "out_of_bounds": detect_out_of_bounds(feats, p),
    }


def main():
    p = load()
    feats = build_features(p)
    print("== 特征包围盒（mm） ==")
    for f in feats:
        print("  %-10s X[%6.2f,%6.2f] Y[%6.2f,%6.2f] Z[%5.2f,%5.2f]"
              % (f["n"], f["x0"], f["x1"], f["y0"], f["y1"], f["z0"], f["z1"]))

    B, D, S, BAT, PCB = (p["body"], p["display"], p["speaker"],
                         p["battery"], p["pcb"])
    T = B["t"]
    bad = detect_out_of_bounds(feats, p)
    print("\n== 越界检查（机身 0..%.1f × 0..%.1f × 0..%.1f） ==" % (B["w"], B["h"], T))
    if bad:
        for item in bad:
            print("  [!] %-10s %s" % (item["n"], "、".join(item["msgs"])))
    else:
        print("  全部在包络内")

    issues = detect_interferences(feats)
    print("\n== 干涉检查（同层重叠即报，已排除设计意图重叠） ==")
    if issues:
        for it in issues:
            print("  [!] %s 与 %s 重叠 %.2f×%.2f×%.2f"
                  % (it["a"], it["b"], it["ox"], it["oy"], it["oz"]))
    else:
        print("  无干涉")

    print("\n== 壁厚检查 ==")
    print("  屏幕凹槽底(Z=%.1f) 与 电池仓底(Z=%.1f) 之间实体壁厚：%.2f mm"
          % (T - D["pocket_depth"], BAT["t"], (T - D["pocket_depth"]) - BAT["t"]))
    print("  喇叭盲孔底(Z=%.2f) 距背面：%.2f mm"
          % (T - S["hole_depth"], T - S["hole_depth"]))
    print("  屏幕右缘(%.1f) 与 板框左缘(%.1f) 间隙：%.2f mm"
          % (D["x"] + D["aa_w"], PCB["x"], PCB["x"] - (D["x"] + D["aa_w"])))

    print("\n结论：干涉 %d 处，越界 %d 处" % (len(issues), len(bad)))
    return len(issues) + len(bad)


if __name__ == "__main__":
    sys.exit(main())
