# -*- coding: utf-8 -*-
"""嘉立创EDA 专业版桥接：由真源 JSON 生成 .eprj3 工程内的 PCB 板框。

链路（均经本机 JLCEDA Pro 4.1.105.0339a6cd 实测确认，见 docs/eda_probe.md）：
  1. CLI `open --headless true` 取得会话
  2. invoke JS：createProject（须显式传 projectName）→ openProject → createPcb
  3. invoke JS：openDocument + waitForDocumentReady → MathPolygon.createPolygon
               → PCB_PrimitivePolyline.create(layer=11 板框层) → pcb_Document.save
  4. CLI `session close` 清理会话

坐标口径：真源 mm，EDA API mil，换算 mil = mm * 1000 / 25.4。
板框层常量 EPCB_LayerId.BOARD_OUTLINE = 11；板框必须用 Polyline，不能用 Line。

用法：
  python tools/jlceda_bridge.py [--params data/product_params.json] [--name shellsync] [--keep]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
LCEDA = "D:/小软件/开发软件/嘉立创EDA软件/lceda-pro/lceda-pro.exe"
PROJECTS_DIR = "C:/Users/Administrator/Documents/LCEDA-Pro/projects"
MM_TO_MIL = 1000.0 / 25.4
BOARD_OUTLINE_LAYER = 11


def run_cli(*args):
    """调用 lceda-pro CLI，返回最后一行 JSON（CLI 首行是 NODE_OPTIONS 告警，须跳过）。"""
    proc = subprocess.run([LCEDA, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
    if not lines:
        raise RuntimeError("CLI 无 JSON 输出: %s" % proc.stdout[:500])
    return json.loads(lines[-1])


def invoke(session, code_file=None, code=None, args_obj=None, timeout=180000):
    cmd = ["invoke", "--session", session, "--timeout", str(timeout)]
    if code_file:
        cmd += ["--code-file", code_file]
    else:
        cmd += ["--code", code]
    if args_obj is not None:
        cmd += ["--args", json.dumps(args_obj, ensure_ascii=False)]
    resp = run_cli(*cmd)
    if not resp.get("ok"):
        raise RuntimeError("invoke 失败: %s" % json.dumps(resp, ensure_ascii=False)[:500])
    return resp["value"]


def create_project(session, friendly_name, project_name):
    """创建 EPRJ3 工程；projectName 必须显式给出，否则 API 内部异常。"""
    code = (
        "const a=__CLI__.args;"
        "const u=await eda.dmt_Project.createProject("
        "a.friendly,a.name,undefined,undefined,a.desc,'eprj3');"
        "return {uuid:u};"
    )
    v = invoke(session, code=code, args_obj={
        "friendly": friendly_name, "name": project_name, "desc": "shellsync board frame",
    })
    if not v.get("uuid"):
        raise RuntimeError("createProject 返回空 UUID")
    return v["uuid"]


def draw_frame(session, project_uuid, width_mm, height_mm):
    """在指定工程内建 PCB、画矩形板框并保存。返回板框图元源数据。"""
    v = invoke(session, code_file=os.path.join(TOOLS, "draw_board_frame.js"),
               args_obj={"projectUuid": project_uuid, "w": width_mm, "h": height_mm},
               timeout=180000)
    if v.get("error"):
        raise RuntimeError("draw_frame 失败: %s" % v["error"])
    steps = dict(v.get("steps", []))
    if steps.get("frameCreated") is not True or steps.get("saved") is not True:
        raise RuntimeError("板框未创建或未保存: %s" % json.dumps(v, ensure_ascii=False))
    return v


def locate_project(project_uuid, friendly_name, out_dir, keep=False):
    """定位工程落盘目录，复制到 out_dir。默认不删除源工程（需人工在 EDA 中管理）。"""
    candidates = [d for d in os.listdir(PROJECTS_DIR) if friendly_name in d]
    if not candidates:
        raise RuntimeError("未找到工程落盘目录（名称含 %s）" % friendly_name)
    src = os.path.join(PROJECTS_DIR, sorted(candidates)[-1])
    dst = os.path.join(out_dir, "fridge_board")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    # 规范化工程索引文件名与内部 name
    idx = [f for f in os.listdir(dst) if f.endswith(".eprj3")]
    if idx:
        old = os.path.join(dst, idx[0])
        new = os.path.join(dst, "fridge_board.eprj3")
        os.replace(old, new)
        with open(new, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["name"] = "fridge_board"
        with open(new, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return src, dst


def main():
    ap = argparse.ArgumentParser(description="真源 JSON → 嘉立创EDA .eprj3 板框")
    ap.add_argument("--params", default=os.path.join(ROOT, "data", "product_params.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "examples"))
    ap.add_argument("--name", default="shellsync_fridge")
    ap.add_argument("--keep", action="store_true", help="保留 EDA 工作区内源工程（默认保留）")
    ns = ap.parse_args()

    with open(ns.params, "r", encoding="utf-8") as f:
        params = json.load(f)
    pcb = params["pcb"]
    w_mm, h_mm = pcb["w"], pcb["h"]
    print("[1/5] 真源板框尺寸：%.1f × %.1f mm" % (w_mm, h_mm))

    # 前置冲突检测：C2 未决策时给出警告（不阻断，但如实报告）
    sys.path.insert(0, TOOLS)
    from validate_geometry import load, audit
    issues = audit(load(ns.params))["interferences"]
    c2 = [i for i in issues if "PCB" in i["a"] or "PCB" in i["b"]]
    if c2:
        print("[!] 检测到 %d 处板框相关干涉（如 C2 磁铁落入板框）：" % len(c2))
        for i in c2:
            print("    %s × %s 重叠 %.2f×%.2f×%.2f mm" %
                  (i["a"], i["b"], i["ox"], i["oy"], i["oz"]))
        print("    当前仅生成名义板框；避让孔/形状待 C2 决策后补。")

    print("[2/5] 打开 headless 会话")
    sess = run_cli("open", "--headless", "true")["value"]["sessionId"]

    try:
        import time
        ts = int(time.time())
        friendly = "%s_%d" % (ns.name, ts)
        proj_name = "shellsync%d" % (ts % 100000000)
        print("[3/5] 创建工程 %s" % friendly)
        uuid = create_project(sess, friendly, proj_name)
        print("[4/5] 绘制板框并保存")
        v = draw_frame(sess, uuid, w_mm, h_mm)
        print("      板框层=%s, 源=%s" % (
            dict(v["steps"]).get("frameLayer"),
            dict(v["steps"]).get("frameSrc")))
        print("[5/5] 复制工程到 %s" % ns.out)
        os.makedirs(ns.out, exist_ok=True)
        src, dst = locate_project(uuid, friendly, ns.out, keep=ns.keep)
        print("      源工程：%s" % src)
        print("      交付工程：%s" % dst)
        print("\n完成。板框 %.1f×%.1f mm 已写入 .eprj3 工程。" % (w_mm, h_mm))
    finally:
        run_cli("session", "close", "--session", sess)
        print("会话已关闭。")


if __name__ == "__main__":
    main()
