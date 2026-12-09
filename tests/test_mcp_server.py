# -*- coding: utf-8 -*-
"""测试案例 5：MCP Server 协议合规与工具调用（subprocess 真实握手）。

验证 MCP 标准流程：initialize → notifications/initialized → tools/list → tools/call。
不依赖任何第三方 SDK，直接驱动 mcp_server.py 的 stdio 通道。
"""
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "mcp_server.py")


class MCPClient:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8")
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
        return json.loads(self.p.stdout.readline())

    def tool(self, name, arguments=None):
        r = self.call("tools/call", {"name": name, "arguments": arguments or {}})
        return r["result"], json.loads(r["result"]["content"][0]["text"])

    def close(self):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.stderr.close()
        self.p.wait(timeout=10)


class TestMCPServer(unittest.TestCase):
    def setUp(self):
        self.c = MCPClient()

    def tearDown(self):
        self.c.close()

    def test_initialize(self):
        r = self.c.call("initialize", {})
        result = r["result"]
        self.assertEqual(result["serverInfo"]["name"], "shellsync")
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertIn("tools", result["capabilities"])

    def test_tools_list(self):
        self.c.call("notifications/initialized", notify=True)
        r = self.c.call("tools/list", {})
        names = [t["name"] for t in r["result"]["tools"]]
        self.assertEqual(names, ["audit_geometry", "list_conflicts",
                                 "simulate_fix", "generate_board_frame"])

    def test_audit_geometry_via_mcp(self):
        _, data = self.c.tool("audit_geometry")
        self.assertEqual(data["interference_count"], 5)
        self.assertEqual(data["out_of_bounds_count"], 0)

    def test_list_conflicts_has_ids(self):
        _, data = self.c.tool("list_conflicts")
        ids = sorted({c["id"] for c in data["conflicts"]})
        self.assertEqual(ids, ["C1", "C2", "C3"])

    def test_simulate_fix_respects_lock(self):
        result, data = self.c.tool("simulate_fix", {
            "patch": {"body": {"w": 140.0}},
            "locked": ["body"],
        })
        self.assertTrue(result["isError"])
        self.assertIn("锁定路径", data["error"])

    def test_simulate_fix_removes_c1_c3(self):
        _, data = self.c.tool("simulate_fix", {
            "patch": {"battery": {"left": 19.8}, "speaker": {"hole_depth": 3.3}},
        })
        self.assertEqual(data["before"]["interference_count"], 5)
        self.assertEqual(data["after"]["interference_count"], 2)
        self.assertEqual(len(data["removed"]), 3)
        self.assertIn("未修改", data["note"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
