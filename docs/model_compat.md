# 模型兼容性验证方案

> 赛事要求：AI Agent 赛道须接入模型，工具生态赛道可按需接入。
> 本项目按「按需接入」验证，用于证明 **MCP 工具可被任意主流模型/Agent 宿主调用**。
> 规则原文口径：同一作品版本、同一组测试样例验证不同厂商，只统计**实测通过**的厂商，每家只计一次；
> 每家须注明模型名称及版本，附测试样例、预期结果与运行命令。**未实测不得标注通过。**

## 统一验证入口

所有厂商走同一 MCP Server（`mcp_server.py`），同一组工具、同一组样例。
模型/Agent 宿主只需按标准 MCP stdio 配置连接，无需为每家改代码。

```json
{
  "mcpServers": {
    "shellsync": {
      "command": "python",
      "args": ["<仓库绝对路径>/mcp_server.py"]
    }
  }
}
```

## 测试样例（三家通用，同一组）

**样例 A · 审计真源**
- 调用：`tools/call` → `audit_geometry`，参数 `{}`
- 预期：`interference_count = 5`、`out_of_bounds_count = 0`

**样例 B · 识别冲突编号**
- 调用：`tools/call` → `list_conflicts`，参数 `{}`
- 预期：返回 5 条，冲突编号集合为 `C1 / C2 / C3`

**样例 C · 增量改版预演（核心）**
- 调用：`tools/call` → `simulate_fix`，参数：
  ```json
  {"patch": {"battery": {"left": 19.8}, "speaker": {"hole_depth": 3.3}},
   "locked": ["body", "display"]}
  ```
- 预期：`before.interference_count = 5` → `after.interference_count = 2`，`removed` 恰为 3 条（C1×2 + C3），
  `added = []`，且提示真源未被修改。

**样例 D · 锁定约束拒绝**
- 调用：`tools/call` → `simulate_fix`，参数：
  ```json
  {"patch": {"body": {"w": 140.0}}, "locked": ["body"]}
  ```
- 预期：`isError = true`，错误信息含「锁定路径」。

## 运行命令（不依赖模型，先自证工具可用）

```bash
python -m unittest tests.test_mcp_server -v
# Ran 6 tests — OK
```

该命令独立验证 MCP 协议与四个工具的预期结果，是厂商实测前的基线。

## 厂商实测记录表

> 状态口径：仅当该厂商的 Agent 宿主按上述配置连接 MCP Server，并实际跑通样例 A~D 后，才可标「通过」。
> 下表初始全部为「待实测」，实测后逐项填写模型名称、版本与实际结果。

| 厂商 | 模型名称 | 版本 | Agent 宿主 / 接入方式 | 样例 A | 样例 B | 样例 C | 样例 D | 状态 |
|---|---|---|---|---|---|---|---|---|
| DeepSeek | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |
| 智谱 GLM | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |
| Google Gemini | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |
| MiniMax | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |
| OpenAI | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |
| Anthropic Claude | 待填 | 待填 | 待填 | 待测 | 待测 | 待测 | 待测 | 待实测 |

## 实测后如何写入 README

在 README「模型接入记录」表中，把对应行由「待实测」改为实际模型名与版本，状态改为「已验证」，
并在本文件附上该次运行的命令与输出片段（证明可复现）。**不要预先填写通过。**
