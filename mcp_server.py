# -*- coding: utf-8 -*-
"""ShellSync MCP Server —— 把板壳协同工具暴露给任意 Agent 调用。

零第三方依赖：Python 标准库实现 MCP 的 stdio 传输 + JSON-RPC 2.0。
这样评委/install 后无需 pip install 即可运行，符合赛事“可复现”要求。

启动（供 Agent 宿主配置）：
    python mcp_server.py

暴露工具（tools/list）：
  - audit_geometry       : 读真源，复算越界与干涉，返回结构化报告
  - list_conflicts       : 列出带定位与重叠量的板壳冲突
  - simulate_fix         : 预演一组参数修改后的干涉变化（不改真源）
  - generate_board_frame : 由真源生成嘉立创EDA .eprj3 板框工程

所有工具只读取 data/product_params.json，不写回真源（generate 仅写 examples/ 产物）。
"""
import json
import os
import sys
import copy
import math

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from validate_geometry import load, audit, PARAMS_PATH  # noqa: E402

PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "shellsync"
SERVER_VERSION = "0.2.0"

TOOLS = [
    {
        "name": "audit_geometry",
        "description": "读取唯一尺寸真源，复算所有特征包围盒，返回越界与干涉报告。不修改任何文件。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "list_conflicts",
        "description": "列出当前真源下的板壳冲突，含参与特征、三轴重叠量与工程冲突编号（C1/C2/C3）。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "simulate_fix",
        "description": "在内存中预演一组参数修改对干涉的影响，返回修改前后对比。绝不写回真源文件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patch": {
                    "type": "object",
                    "description": "参数补丁，形如 {\"battery\":{\"left\":19.8},\"speaker\":{\"hole_depth\":3.3}}",
                    "additionalProperties": True,
                },
                "locked": {
                    "type": "array",
                    "description": "锁定路径列表，如 [\"body\",\"display\"]；补丁若触碰这些路径则拒绝。",
                    "items": {"type": "string"},
                },
            },
            "required": ["patch"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_board_frame",
        "description": "由真源 pcb 段生成嘉立创EDA .eprj3 板框工程。需本机安装 EDA 专业版 v4.1.70+，可能耗时数秒。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "工程友好名前缀"},
            },
            "additionalProperties": False,
        },
    },
]


# ---------- 工具实现 ----------

def apply_patch(base, patch, locked=None):
    """深拷贝后应用补丁；locked 中的顶层路径被触碰则抛错。"""
    if locked:
        touched = [k for k in patch if k in locked]
        if touched:
            raise ValueError("锁定路径不可修改: %s" % touched)
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if k not in out:
            raise ValueError("未知参数分组: %s" % k)
        if not isinstance(out[k], dict) or not isinstance(v, dict):
            raise ValueError("参数分组 %s 的值必须是对象" % k)
        for fk, fv in v.items():
            if k == "pcb" and fk in ("w", "h") and fv != base[k][fk]:
                raise ValueError("本案例锁定 PCB 尺寸，禁止缩板或扩板")
            if fk not in out[k] and not (k == "magnet" and fk in ("left_x", "right_x")):
                raise ValueError("未知参数字段: %s.%s" % (k, fk))
            if type(fv) not in (int, float) or not math.isfinite(fv) or fv <= 0:
                raise ValueError("预演仅接受有限正数")
            if type(out[k].get(fk, 1)) not in (int, float):
                raise ValueError("仅支持数值字段")
            out[k][fk] = fv
    return out


def tool_audit_geometry(args):
    result = audit(load())
    return {
        "interference_count": len(result["interferences"]),
        "out_of_bounds_count": len(result["out_of_bounds"]),
        "interferences": result["interferences"],
        "out_of_bounds": result["out_of_bounds"],
        "source": "data/product_params.json",
    }


CONFLICT_ID = {
    frozenset(("磁铁1", "电池仓")): "C1",
    frozenset(("磁铁2", "电池仓")): "C1",
    frozenset(("磁铁3", "PCB板框")): "C2",
    frozenset(("磁铁4", "PCB板框")): "C2",
    frozenset(("喇叭孔阵区", "USB-C通道")): "C3",
}


def tool_list_conflicts(args):
    result = audit(load())
    items = []
    for it in result["interferences"]:
        cid = CONFLICT_ID.get(frozenset((it["a"], it["b"])))
        items.append({
            "id": cid,
            "between": [it["a"], it["b"]],
            "overlap_mm": {"x": round(it["ox"], 3),
                           "y": round(it["oy"], 3),
                           "z": round(it["oz"], 3)},
        })
    return {"count": len(items), "conflicts": items}


def tool_simulate_fix(args):
    patch = args.get("patch")
    if not isinstance(patch, dict):
        raise ValueError("patch 必须是对象")
    locked = args.get("locked") or []
    base = load()
    before = audit(base)
    fixed = apply_patch(base, patch, locked)
    after = audit(fixed)
    return {
        "before": {"interference_count": len(before["interferences"]),
                   "out_of_bounds_count": len(before["out_of_bounds"])},
        "after": {"interference_count": len(after["interferences"]),
                  "out_of_bounds_count": len(after["out_of_bounds"])},
        "removed": [
            {"between": [i["a"], i["b"]],
             "overlap_mm": {"x": round(i["ox"], 3), "y": round(i["oy"], 3), "z": round(i["oz"], 3)}}
            for i in before["interferences"]
            if not any(j["a"] == i["a"] and j["b"] == i["b"] for j in after["interferences"])
        ],
        "added": [
            {"between": [i["a"], i["b"]],
             "overlap_mm": {"x": round(i["ox"], 3), "y": round(i["oy"], 3), "z": round(i["oz"], 3)}}
            for i in after["interferences"]
            if not any(j["a"] == i["a"] and j["b"] == i["b"] for j in before["interferences"])
        ],
        "note": "仅内存预演，真源文件未修改",
    }


def tool_generate_board_frame(args):
    import subprocess
    name = args.get("name") or "shellsync_mcp"
    script = os.path.join(ROOT, "tools", "jlceda_bridge.py")
    proc = subprocess.run([sys.executable, script, "--name", name],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-2000:],
        "success": proc.returncode == 0,
    }


TOOL_IMPL = {
    "audit_geometry": tool_audit_geometry,
    "list_conflicts": tool_list_conflicts,
    "simulate_fix": tool_simulate_fix,
    "generate_board_frame": tool_generate_board_frame,
}


# ---------- MCP / JSON-RPC 2.0 层 ----------

def result_text(data):
    return [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}]


def dispatch(msg):
    """处理单条 JSON-RPC 消息，返回响应 dict；通知返回 None。"""
    method = msg.get("method")
    params = msg.get("params") or {}
    mid = msg.get("id")

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": mid,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name not in TOOL_IMPL:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": "未知工具: %s" % name}}
        try:
            data = TOOL_IMPL[name](arguments)
            return {"jsonrpc": "2.0", "id": mid,
                    "result": {"content": result_text(data), "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid,
                    "result": {"content": result_text({"error": str(e)}), "isError": True}}
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": "未知方法: %s" % method}}


def serve():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0", "id": None,
                "error": {"code": -32700, "message": "JSON 解析错误"},
            }, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = dispatch(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve()
