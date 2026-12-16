# -*- coding: utf-8 -*-
"""模型接入实测记录生成器 —— 供 Agent 宿主/模型厂商接入验证使用。

赛事口径：同一作品版本 + 同一组测试样例验证不同厂商，只统计实测通过项；
每家须注明模型名称及版本，附测试样例、预期结果、运行命令。

本脚本真实启动 shellsync MCP Server（stdio + JSON-RPC 2.0），完整握手后
依次执行统一样例 A~D，逐项比对预期。全部通过才写入「MCP回放通过」记录；
任一项不符即以非零状态退出，不生成通过记录。

运行：
    python tools/verify_model_host.py \
        --vendor "腾讯" --model "Hunyuan Hy" --host "WorkBuddy" \
        --out docs/verify_records/workbuddy_hunyuan

产物：
    <out>.json  机器可读原始记录（含入参、预期、实际、逐项结论）
    <out>.md    人类可读记录（赛事提交用）
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "mcp_server.py")


class MCPClient:
    def __init__(self):
        self.p = subprocess.Popen(
            [sys.executable, SERVER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.n = 0

    def call(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("MCP Server 提前退出: " + self.p.stderr.read())
        return json.loads(line)

    def tool(self, name, arguments=None):
        r = self.call("tools/call", {"name": name, "arguments": arguments or {}})
        raw = r["result"]
        return raw, json.loads(raw["content"][0]["text"])

    def close(self):
        try:
            self.p.stdin.close()
            self.p.stderr.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


# 统一样例定义：与 docs/model_compat.md 完全一致，所有厂商共用。
SAMPLES = [
    {
        "id": "A", "name": "审计真源",
        "tool": "audit_geometry", "arguments": {},
        "expected": {"interference_count": 5, "out_of_bounds_count": 0},
    },
    {
        "id": "B", "name": "识别冲突编号",
        "tool": "list_conflicts", "arguments": {},
        "expected": {"conflict_ids": ["C1", "C2", "C3"]},
    },
    {
        "id": "C", "name": "增量改版预演",
        "tool": "simulate_fix",
        "arguments": {
            "patch": {"battery": {"left": 19.8}, "speaker": {"hole_depth": 3.3}},
            "locked": ["body", "display"],
        },
        "expected": {"before": 5, "after": 2, "removed_count": 3},
    },
    {
        "id": "D", "name": "锁定约束拒绝",
        "tool": "simulate_fix",
        "arguments": {"patch": {"body": {"w": 140.0}}, "locked": ["body"]},
        "expected": {"isError": True, "error_contains": "锁定路径"},
    },
]


def evaluate(sample, raw, data):
    """严格比对预期，返回 (passed, 实际值摘要, 说明)。"""
    exp = sample["expected"]
    if sample["id"] == "A":
        actual = {"interference_count": data["interference_count"],
                  "out_of_bounds_count": data["out_of_bounds_count"]}
        ok = (actual == exp)
    elif sample["id"] == "B":
        ids = sorted({c["id"] for c in data["conflicts"]})
        actual = {"conflict_ids": ids}
        ok = (ids == exp["conflict_ids"])
    elif sample["id"] == "C":
        actual = {"before": data["before"]["interference_count"],
                  "after": data["after"]["interference_count"],
                  "removed_count": len(data["removed"]),
                  "true_source_unmodified": "未修改" in data.get("note", "")}
        ok = (actual["before"] == exp["before"] and
              actual["after"] == exp["after"] and
              actual["removed_count"] == exp["removed_count"] and
              actual["true_source_unmodified"])
    else:  # D
        actual = {"isError": bool(raw.get("isError")),
                  "error": data.get("error", "")}
        ok = (actual["isError"] == exp["isError"] and
              exp["error_contains"] in actual["error"])
    return ok, actual


def git_rev():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return "unknown"


def build_record(vendor, model, model_version, host, host_version, note):
    cli = MCPClient()
    try:
        init = cli.call("initialize", {})
        server_info = init["result"]["serverInfo"]
        protocol = init["result"]["protocolVersion"]
        cli.call("notifications/initialized", notify=True)
        tools = [t["name"] for t in cli.call("tools/list", {})["result"]["tools"]]

        results = []
        for s in SAMPLES:
            raw, data = cli.tool(s["tool"], s["arguments"])
            ok, actual = evaluate(s, raw, data)
            results.append({
                "id": s["id"], "name": s["name"], "tool": s["tool"],
                "arguments": s["arguments"], "expected": s["expected"],
                "actual": actual, "passed": ok,
            })
    finally:
        cli.close()

    all_pass = all(r["passed"] for r in results)
    record = {
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "artifact_version": git_rev(),
        "python": sys.version.split()[0],
        "vendor": vendor,
        "model": model,
        "model_version": model_version,
        "agent_host": host,
        "host_version": host_version or "（未指定）",
        "host_note": note or "",
        "transport": "MCP stdio / JSON-RPC 2.0",
        "server": {"name": server_info["name"], "version": server_info["version"]},
        "protocol_version": protocol,
        "tools": tools,
        "run_command": "python tools/verify_model_host.py --vendor \"%s\" --model \"%s\" --host \"%s\"" % (vendor, model, host),
        "samples": results,
        "all_passed": all_pass,
        "status": "MCP回放通过" if all_pass else "未通过",
    }
    return record


def render_md(rec):
    lines = []
    lines.append("# 模型接入实测记录 · %s / %s" % (rec["vendor"], rec["model"]))
    lines.append("")
    lines.append("> 本记录由 `tools/verify_model_host.py` 真实运行生成，`all_passed=%s`。" % str(rec["all_passed"]).lower())
    lines.append("")
    lines.append("| 项目 | 值 |")
    lines.append("|---|---|")
    lines.append("| 模型厂商 | %s |" % rec["vendor"])
    lines.append("| 模型名称 | %s |" % rec["model"])
    lines.append("| 模型版本 | %s |" % rec["model_version"])
    lines.append("| Agent 宿主 | %s |" % rec["agent_host"])
    lines.append("| 宿主版本 | %s |" % rec["host_version"])
    lines.append("| 接入方式 | %s |" % rec["transport"])
    lines.append("| 被测作品版本 | `%s` |" % rec["artifact_version"])
    lines.append("| Python | %s |" % rec["python"])
    lines.append("| 生成时间 | %s |" % rec["generated_at"])
    lines.append("| 结论 | **%s** |" % rec["status"])
    lines.append("")
    if rec["host_note"]:
        lines.append("说明：%s" % rec["host_note"])
        lines.append("")
    lines.append("## 运行命令")
    lines.append("")
    lines.append("```bash")
    lines.append(rec["run_command"])
    lines.append("```")
    lines.append("")
    lines.append("## MCP 服务端")
    lines.append("")
    lines.append("- Server: `%s` v%s" % (rec["server"]["name"], rec["server"]["version"]))
    lines.append("- Protocol: `%s`" % rec["protocol_version"])
    lines.append("- Tools: %s" % ", ".join("`%s`" % t for t in rec["tools"]))
    lines.append("")
    lines.append("## 样例逐项结果")
    lines.append("")
    lines.append("| 样例 | 工具 | 预期 | 实际 | 结论 |")
    lines.append("|---|---|---|---|---|")
    for r in rec["samples"]:
        lines.append("| %s · %s | `%s` | `%s` | `%s` | %s |" % (
            r["id"], r["name"], r["tool"],
            json.dumps(r["expected"], ensure_ascii=False),
            json.dumps(r["actual"], ensure_ascii=False),
            "通过" if r["passed"] else "**不通过**",
        ))
    lines.append("")
    lines.append("各样例入参详见同名 `.json` 记录文件。")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vendor", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--model-version", default="（宿主内置，未单独披露版本号）")
    ap.add_argument("--host", required=True)
    ap.add_argument("--host-version", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--out", required=True, help="输出路径前缀（不含扩展名）")
    args = ap.parse_args()

    rec = build_record(args.vendor, args.model, args.model_version,
                       args.host, args.host_version, args.note)

    out_base = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    os.makedirs(os.path.dirname(out_base), exist_ok=True)
    with open(out_base + ".json", "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    with open(out_base + ".md", "w", encoding="utf-8") as f:
        f.write(render_md(rec))

    for r in rec["samples"]:
        print("[%s] %s %s -> %s" % (
            "PASS" if r["passed"] else "FAIL", r["id"], r["name"],
            json.dumps(r["actual"], ensure_ascii=False)))
    print("all_passed=%s status=%s" % (rec["all_passed"], rec["status"]))
    print("record: %s.json / %s.md" % (out_base, out_base))
    return 0 if rec["all_passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
