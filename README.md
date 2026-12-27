# 板壳协同 ShellSync｜让外壳改版自动传导到 PCB 板

> 参赛项目 · **工具生态赛道**
> 活动：嘉立创EDA AI驱动硬件开发工具生态热身赛
> 参赛话题：`#嘉立创EDA AI生态热身赛`

## 一句话说明

把结构外壳与 PCB 板框的尺寸收敛到**一个 JSON 真源**：改一处参数，Fusion 外壳与嘉立创EDA 板框同时重建，并在生成前自动检出板-壳干涉，输出带定位与修复选项的冲突清单。

## 要解决的问题

硬件开发中，结构工程师在 CAD 出外壳尺寸，硬件工程师在 EDA 另画板框，两者靠截图和表格传递。外壳一旦改版（移旋钮、加深电池仓、改圆角），板框不会自动跟随，只能人工重画并逐项核对。干涉往往到装配或加工阶段才暴露。

本项目的验证载体是一个 **133×78×10 mm 墨水屏冰箱贴**。其外壳与 36×72 板框之间真实存在 5 处干涉，其中 2 处在画板框时才被发现，直接阻塞 PCB 开工。这些冲突不是设计能力问题，而是两个软件之间没有共同真源。

## 核心能力

| 能力 | 状态 | 入口 |
|---|---|---|
| 单一尺寸真源（机身/屏/板框/磁铁/电池/接口/孔阵） | 已实现 | `data/product_params.json` |
| 几何冲突前置检测（包围盒 + 层高干涉，带三轴重叠量） | 已实现 | `tools/validate_geometry.py` |
| 真源驱动 Fusion 参数化重建外壳 → STEP/STL | 已实现 | `tools/fusion_model.py` |
| 冰箱贴场景回归基线（C1/C2/C3 共 5 处干涉） | 已实现 | `tests/` |
| 真源驱动嘉立创EDA 生成板框（.eprj3） | 已实现 | `tools/jlceda_bridge.py` + `tools/draw_board_frame.js`，样例 `examples/fridge_board/` |
| EDA API 探测记录（可复现） | 已实现 | `docs/eda_probe.md` |
| 磁铁避让孔 / 异形板框（C2/C5 决策后） | 规划中 | 待 C2 决策 |
| 增量改版 patch 预演 + 约束锁定 | 已实现 | `mcp_server.py` 的 `simulate_fix`，触碰锁定路径即拒绝 |
| MCP Server 封装（供任意 Agent 调用） | 已实现 | 标准库实现 MCP stdio + JSON-RPC，`python mcp_server.py` 启动，零第三方依赖 |
| 模型兼容性验证方案 | 已实现 | `tools/verify_model_host.py` 生成可复现记录；本地 MCP 回放 4/4，模型调用待取证（见 `docs/verify_records/`） |
| AI 自然语言 → 结构化 patch（模型侧解析） | 规划中 | 由 Agent 通过 MCP 工具完成，不需额外代码 |

**已知限制（如实说明）**：当前干涉检测基于轴对齐包围盒，适用于本场景的方形/圆形特征；曲面精确求交、走线拓扑（冲突 C5）尚未纳入自动检测。`validate_geometry.py` 只读取真源，不写回。

## Rev.G 离线改版

运行 `python tools/proposal.py`，打开 [对比报告](build/rev-g/index.html)（本地生成）。候选参数另存为同目录 product_params.json。原始参数保持不变。报告仅适用于本仓库的 Rev.G 基线。
磁铁中心调整到 X 13 / 88.4、Y 7.5 / 70.5 mm。扬声器孔深 3.05 mm。试算值须经结构和声学复核。
[阶段验收计划](docs/开发计划.md)

## 安装与运行

要求 Python 3.8+，无第三方依赖（标准库即可运行自检与测试）。

```bash
git clone https://github.com/1531561/shellsync.git
cd shellsync

# 1. 几何自检（打印全部特征包围盒、越界、干涉）
python tools/validate_geometry.py

# 2. 运行测试案例（8 个文件，44 项测试）
python -m unittest discover -s tests -v

# 3. 由真源生成嘉立创EDA 板框工程（需本机装 EDA 专业版 v4.1.70+）
python tools/jlceda_bridge.py
# 产物：examples/fridge_board/fridge_board.eprj3（用嘉立创EDA 打开即可）

# 4. 启动 MCP Server（供 Agent 宿主连接）
python mcp_server.py
# 宿主配置见 docs/model_compat.md
```

Fusion 外壳重建需在 Autodesk Fusion 360 中运行：
实用程序 → 脚本和附加模块 → 脚本页 → 添加 `tools/fusion_model.py` → 运行。
运行后自动导出 STEP / STL 到脚本所在目录。改 `data/product_params.json` 后重新运行即全模型联动。

## 测试案例（8 个，均可运行）

| 案例 | 文件 | 预期结果 |
|---|---|---|
| 禁布区落盘检查 | tests/test_region_demo.py | 拒绝错误 ID、层、规则及位置 |
| 磁铁避让 | tests/test_keepouts.py | 基线两处，候选零处，板框不匹配时拒绝 |
| 约束改版 | `tests/test_proposal.py` | 原板保留，缩板及不可行间隙被拒绝 |
| C1/C2/C3 冲突基线回归 | `tests/test_conflict_baseline.py` | 冻结真源下恰好检出 5 处已知干涉，坐标与重叠量符合基线 |
| 真源单点改动传导 | `tests/test_single_source.py` | 修改电池仓/磁铁参数后，干涉集合按预期变化，验证离线检测响应 |
| 离线：参数修复闭环 | `tests/test_end_to_end.py` | 应用修复参数后干涉数由 5 降为 0，且结果幂等 |
| EDA 板框桥接（离线核验） | `tests/test_eda_bridge.py` | mm→mil 换算正确；样例工程板框为真源 36×72mm、板框层 11 |
| MCP 协议与工具调用 | `tests/test_mcp_server.py` | 握手/工具列举/四工具调用均合规；锁定路径触碰即拒绝 |

## 模型接入记录

本项目为工具生态赛道，模型接入为按需项。赛事规则明确 WorkBuddy 为合规 Agent 宿主，且「只统计实测通过的厂商」。
统一验证入口为 `tools/verify_model_host.py`，可复现记录见 `docs/verify_records/`，完整方案见 `docs/model_compat.md`。

| 厂商 | 模型及版本 | 宿主 / 接入方式 | 样例 A~D | 状态 |
|---|---|---|---|---|
| Tencent（腾讯） | Hunyuan Hy · WorkBuddy 内置 | WorkBuddy Desktop / MCP stdio | 4/4 通过 | **仅 MCP 回放通过** |
| DeepSeek | 待填 | 待填 | 待测 | 待实测 |
| 智谱 GLM | 待填 | 待填 | 待测 | 待实测 |
| Google Gemini | 待填 | 待填 | 待测 | 待实测 |
| MiniMax | 待填 | 待填 | 待测 | 待实测 |
| OpenAI | 待填 | 待填 | 待测 | 待实测 |
| Anthropic Claude | 待填 | 待填 | 待测 | 待实测 |

复现工具回放记录（输出至临时目录）：

```bash
python tools/verify_model_host.py --vendor "Tencent" --model "Hunyuan Hy" \
  --host "WorkBuddy" --out build/rev-g/mcp_replay
# all_passed=true  status=MCP回放通过
```

> 说明：同一作品版本、同一组测试样例（A~D）验证；每家注明模型名称与版本，附测试样例、预期结果与运行命令。
> 未实测厂商不计入兼容性加分，属规则允许的正常状态；不预先标注通过。

## 验收表

见 `docs/验收表.md`。逐项对照立项目标，标注已实现 / 规划中 / 已知限制。

## 目录结构

```
shellsync/
├── data/product_params.json        # 唯一尺寸真源
├── tools/
│   ├── validate_geometry.py        # 离线几何自检（可库用）
│   ├── fusion_model.py             # Fusion 360 参数化建模
│   ├── fridge_addin/               # Fusion 附加模块
│   ├── jlceda_bridge.py            # 真源 → EDA 板框工程（入口）
│   └── draw_board_frame.js         # EDA 端板框绘制脚本
├── mcp_server.py                   # MCP Server 入口（零第三方依赖）
├── tests/                          # 8 个可运行测试案例
├── docs/
│   ├── 验收表.md                   # 目标-实现对照
│   ├── eda_probe.md                # EDA API 探测记录
│   └── model_compat.md             # 模型兼容性验证方案
├── examples/fridge_board/          # 生成的 .eprj3 样例工程
└── README.md
```

## 原创性说明

本仓库于赛事期间（2026-12-09）新建，提交历史从项目启动阶段连续记录。`data/product_params.json` 与 `tools/` 下的建模/自检脚本源自同一作者在赛事期间开发的智能冰箱贴工程，本项目将其重构为通用板壳协同工具，并以该工程作为真实验证案例。冰箱贴仅为验证载体，参赛作品本体为工具链。

## 12 月 18 日 · EDA 矩形板框回读

运行 `python tools/check_board.py` 检查仓库样例，或用 `python tools/check_board.py 文件.epcb2 --params 参数.json` 指定副本。按板框层 11 筛选唯一矩形 POLY，检查板内局部原点和四边偏差（左、下、右、上）。通过返回 0，任一边偏差超过 0.01 mm 返回 1，缺失、重复或不支持的矩形格式返回 2。

样例回读 35.99999912 × 72.00000078 mm。仅验证磁盘记录与 JSON 的一致性，尚未验证 STEP 对齐、实物公差、异形轮廓和禁布区。

## 12 月 19 日 · 磁铁禁布区预览

在仓库根目录运行 `python -m tools.keepouts`。默认间隙 0.5 mm，原版磁铁 3、4 各产生一个 13 × 13 mm 矩形。先运行 `python tools/proposal.py`，再运行 `python -m tools.keepouts --params build/rev-g/product_params.json`，候选应返回空列表。追加 `--gap 0.6` 可复现板边两条 0.1 mm 宽的避让区域。

按 PCB 左下角局部坐标输出 [左, 下, 右, 上]，单位 mm。以圆形投影判断是否进入名义板框，相切忽略，进入时裁剪保守外接矩形。只读预览，不写入 EDA。禁布不能消除磁铁与板材本身的实体干涉。

## 12 月 21 日 · 嘉立创 EDA 顶层禁布区实测

检查 tools/jlceda_bridge.py 的 LCEDA 是否与本机一致，再从仓库根目录运行 `python -m tools.region_demo`。当前版本直接打开 build/ShellSyncTest_* 下新复制的样例工程，保留副本供复核。

同一会话内先写入两个顶层禁止元件、布线的区域，再次调用新增 0 个。名称回读为空，改用图元 ID 集合保护，关闭会话后核验文件中两个 ID、规则和矩形参数（容差 0.01 mm）。当时尚未验证底层规则与带铜工程。

## 12 月 23 日 · 跨会话更新

运行 `python -m tools.region_demo`，首次会话关闭后按 .eprj3 文件路径重新打开独立工程。把右侧磁铁中心 X 从 120 改为 119 mm，按原位置匹配图元 ID，原位修改两处顶层禁布区。落盘核验两处均左移 1 mm，ID 集合及板框保持不变。仅在同一次命令内保留 ID，不能直接接管任意已有工程。

离线测试覆盖无变化、锁定、手动移动和磁铁数量变化。遇到额外区域时停止。本次使用无铜样例，带铜验证见下节。

## 12 月 25 日 · 带铜工程保护

在嘉立创 EDA 专业版环境执行 `python -m tools.region_demo`。在样例副本的顶层创建两枚 GND 焊盘、一条连接走线和一块实心铺铜。按 API 返回的四个 ID 从 PCB 文件读取图元，缺失、重复或网络和层不符均报错。首次写入两处禁布区、重复调用新增零处，关闭后重开并左移两处禁布区 1 mm。对比三个阶段，四个图元的 ID 和保存属性全部一致。

测试图元位于禁布区移动范围之外。此项仅验证铺铜定义，未检查重新覆铜后的实际铜面、DRC 或用户生产板。离线测试 `python -m unittest discover -s tests -p test_region_demo.py` 可验证缺失、重复与属性变化检测。

## 12 月 27 日 · 分层走线保护

分别运行 `python -m tools.region_demo --layer 1`（顶层）与 `python -m tools.region_demo --layer 2`（底层）。各生成一个独立副本。禁布区矩形按半线宽向外扩展后检查同层直线，相切也拦截，角部判断偏保守。故意把磁铁 3 的测试区域放到 GND 走线上，预期拒绝并核对 PCB 文件字节未变。随后正常左移 1 mm，保存并复核两处区域和四个铜图元。

成功后 build/ShellSyncTest_*/scene.json 输出板框尺寸、层号、测试走线和三组区域，单位 mm，原点为 PCB 左下角。区域为输入目标值，落盘结果另按 0.01 mm 容差验证。当前仅在独立副本上做写前直线检查，未覆盖弧线、焊盘碰撞、并发编辑或完整 DRC。
