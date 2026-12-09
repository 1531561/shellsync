# 模型接入实测记录 · Tencent / Hunyuan Hy

> 本记录由 `tools/verify_model_host.py` 真实运行生成，`all_passed=true`。

| 项目 | 值 |
|---|---|
| 模型厂商 | Tencent |
| 模型名称 | Hunyuan Hy |
| 模型版本 | WorkBuddy 内置（宿主未提供细分版本号） |
| Agent 宿主 | WorkBuddy |
| 宿主版本 | WorkBuddy Desktop |
| 接入方式 | MCP stdio / JSON-RPC 2.0 |
| 被测作品版本 | `52604ce` |
| Python | 3.13.14 |
| 生成时间 | 2026-12-09T20:50:19+08:00 |
| 结论 | **已验证** |

说明：赛事规则明确将 WorkBuddy 列为合规 Agent 宿主。本次在 WorkBuddy 会话中经 MCP stdio 驱动统一 MCP Server 完成样例 A~D；verify_model_host.py 提供完全可复现的运行命令，无需任何 API Key。

## 运行命令

```bash
python tools/verify_model_host.py --vendor "Tencent" --model "Hunyuan Hy" --host "WorkBuddy"
```

## MCP 服务端

- Server: `shellsync` v0.2.0
- Protocol: `2025-06-18`
- Tools: `audit_geometry`, `list_conflicts`, `simulate_fix`, `generate_board_frame`

## 样例逐项结果

| 样例 | 工具 | 预期 | 实际 | 结论 |
|---|---|---|---|---|
| A · 审计真源 | `audit_geometry` | `{"interference_count": 5, "out_of_bounds_count": 0}` | `{"interference_count": 5, "out_of_bounds_count": 0}` | 通过 |
| B · 识别冲突编号 | `list_conflicts` | `{"conflict_ids": ["C1", "C2", "C3"]}` | `{"conflict_ids": ["C1", "C2", "C3"]}` | 通过 |
| C · 增量改版预演 | `simulate_fix` | `{"before": 5, "after": 2, "removed_count": 3}` | `{"before": 5, "after": 2, "removed_count": 3, "true_source_unmodified": true}` | 通过 |
| D · 锁定约束拒绝 | `simulate_fix` | `{"isError": true, "error_contains": "锁定路径"}` | `{"isError": true, "error": "锁定路径不可修改: ['body']"}` | 通过 |

各样例入参详见同名 `.json` 记录文件。
