"""Rev.G 约束改版示例。所有长度为毫米。"""
import copy
import json
from pathlib import Path

from validate_geometry import audit, load, overlap


def propose(base, gap=0.5, usb_gap=0.3):
    if not 0 < gap <= 1:
        raise ValueError("本案例支持 0 < 间隙 ≤ 1 mm")
    p = copy.deepcopy(base)
    b, bat, pcb, g = (p[k] for k in ("body", "battery", "pcb", "magnet"))
    r = g["d"] / 2
    edge = (b["h"] - bat["h"]) / 2 - r - gap
    if edge - r < 1 or pcb["x"] - 2*r - gap < 1:
        raise ValueError("磁铁边缘余量不足 1 mm")
    g.update(edge=edge, left_x=base["magnet"].get("left_x", base["magnet"]["edge"]),
             right_x=pcb["x"] - r - gap)
    if not 0 < usb_gap <= 1:
        raise ValueError("USB 间隙超出范围")
    depth = (b["t"] - p["usbc"]["h"]) / 2 - usb_gap
    if depth < p["speaker"]["body_t"] + 0.2:
        raise ValueError("盲孔深度不足以可靠连通扬声器腔，需重新设计")
    p["speaker"]["hole_depth"] = round(depth, 6)
    result = audit(p)
    if result["out_of_bounds"] or result["interferences"]:
        raise ValueError("候选仍存在越界或干涉")
    for a in result["features"]:
        if not (a["n"].startswith("磁铁") or a["n"] == "喇叭孔阵区"):
            continue
        for c in result["features"]:
            if a is c or (a["n"] == "喇叭孔阵区" and c["n"] == "喇叭腔"):
                continue
            limit = usb_gap if a["n"] == "喇叭孔阵区" else gap
            if min(overlap(a, c)) > -limit + 1e-8:
                raise ValueError(a["n"] + " 与 " + c["n"] + " 间距不足")
    for key in ("magnet", "speaker", "pcb", "battery"):
        p[key].pop("_note", None)
    p.pop("_conflicts", None)
    return p


def drawing(report):
    colors = {"电池仓": "#c7e8fc", "PCB板框": "#97dfc1", "USB-C通道": "#efb45c"}
    parts = ['<svg viewBox="-2 -2 137 82"><g transform="translate(0 78) scale(1 -1)">',
             '<rect width="133" height="78" rx="4" fill="#eef2f6"/>']
    for f in report["features"]:
        x,y,w,h = f["x0"], f["y0"], f["x1"]-f["x0"], f["y1"]-f["y0"]
        name = f["n"]
        if name in colors:
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{colors[name]}"/>')
    for f in report["features"]:
        if f["n"].startswith("磁铁"):
            color = "#d74842" if any(f["n"] in (i["a"],i["b"]) for i in report["interferences"]) else "#365779"
            parts.append(f"""<circle cx="{f['x0']+6}" cy="{f['y0']+6}" r="6" fill="{color}" opacity=".86"/>""")
    return ''.join(parts) + '</g><g font-size="4" text-anchor="middle" fill="#15344a"><text x="50" y="40">电池仓</text><text x="113" y="40">PCB 36 × 72</text></g></svg>'


if __name__ == "__main__":
    base = load()
    candidate = propose(base)
    out = Path(__file__).resolve().parents[1] / "build" / "rev-g"
    out.mkdir(parents=True, exist_ok=True)
    (out / "product_params.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf8")
    html = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>ShellSync · Rev.G</title>
    <style>body{background:#eef3f8;color:#15344a;font:16px/1.8 system-ui;margin:6vw auto;width:90%;max-width:1150px}
    main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:20px}
    article{background:white;padding:24px;border-radius:18px}b{color:#067464}h1{line-height:1.3}svg{width:100%}</style>
    <b>SHELLSYNC　/　REV.G　　结构预审</b><h1>保留整块 PCB，调整四处磁铁沉孔</h1>
    <p>机身 133 × 78 × 10 mm　·　板框、电池、屏幕、接口位置固定　·　背面结构 XY 投影，原点在左下</p><main>"""
    for title, p in (("原始设计",base),("候选方案",candidate)):
        report = audit(p)
        g = p["magnet"]
        gap = (p["body"]["t"]-p["usbc"]["h"])/2-p["speaker"]["hole_depth"]
        html += f"""<article><b>{title}　/　{len(report['interferences'])} 处干涉</b>{drawing(report)}
        磁铁中心 X　{g.get('left_x',g['edge'])}、{g.get('right_x',133-g['edge'])} mm<br>
        磁铁中心 Y　{g['edge']}、{78-g['edge']} mm<br>
        扬声器盲孔深度　{p['speaker']['hole_depth']} mm<br>
        盲孔至 USB-C 通道 Z 间隙　{gap:+.2f} mm</article>"""
    html += """</main><p>红色圆标出与电池仓或板框干涉的磁铁，橙色为 USB-C。扬声器孔阵与 USB-C 的高度关系见上方数据。</p>
    <p>仅检查已建模包围盒。磁铁试算间隙 0.50 mm，USB-C 试算间隙 0.30 mm。盲孔与喇叭腔的深度差为 0.25 mm，仍需核对加工公差、声学、磁吸稳定性、卡扣和排线。</p>"""
    (out / "index.html").write_text(html, encoding="utf8")
    print(out)
