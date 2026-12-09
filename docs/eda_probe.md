# 嘉立创EDA 桥接 API 探测记录

> 所有结论均来自本机 `lceda-pro` CLI 的 `--help` / `doc` 输出与实测，遵循官方「discover, don't recall」原则。
> 客户端版本：**JLCEDA Pro 4.1.105.0339a6cd**（bridgeVersion 同版本号）。

## 环境事实

- CLI 可执行文件：`D:/小软件/开发软件/嘉立创EDA软件/lceda-pro/lceda-pro.exe`
- 工程落盘目录：`C:/Users/Administrator/Documents/LCEDA-Pro/projects/`
- 登录态：`eda.sys_Environment.getUserInfo()` 同步返回 `{username: eda_xzyznuwg, ...}`，实测可用。
- 前端数据单位：`eda.sys_Unit.getFrontendDataUnit()` → `"mil"`；真源 mm，故换算 `mil = mm * 1000 / 25.4`。

## 关键命令（help 导出）

```
lceda-pro --help                          # 命令总表
lceda-pro open --headless true            # 取得 sessionId
lceda-pro invoke --session <id> --code-file <js> --args '<json>'
lceda-pro session close --session <id>    # 清理
lceda-pro doc api --class-name <类> --method-name <方法>
lceda-pro doc format --class-name <类型>
```

注意：Windows 终端 PowerShell 捕获不到 stdout，须用管道或进程重定向；本桥接用 Python `subprocess.run(capture_output=True)` 正常。

## API 关键结论（逐条实测）

| 结论 | 依据 |
|---|---|
| 板框层 `BOARD_OUTLINE = 11` | `doc api --class-name EPCB_LayerId` |
| 板框**必须**用 `PCB_PrimitivePolyline.create`，`PCB_PrimitiveLine.create` 不适用板框层 | `doc api --class-name PCB_PrimitiveLine --method-name create` 备注 |
| 折线由 `pcb_MathPolygon.createPolygon(['R',x,y,w,h,rot,r])` 构造 | doc 示例，实测 |
| 画布 API 前置：须 `openDocument(uuid)` + `waitForDocumentReady` | `doc api --class-name DMT_EditorControl` |
| `createProject` **必须显式传 projectName**，省略时抛 `Cannot read properties of undefined (reading 'username')` | 实测对比：省略失败 / 显式传成功 |
| `createPcb()` 不传 boardName 会自动附带一块空 PCB；如需干净工程应改用 createBoard(pcbUuid=...) | `doc api --class-name DMT_Pcb --method-name createPcb` 备注 |
| `pcb_Document.save()` 在 headless 下可能返回 true 但未落盘，须二次核验文件 | save 方法备注 → 本桥接 `locate_project` 复制并 grep POLY 验证 |
| EPRJ3 为文件夹工程，`.eprj3` 为索引 JSON，`pcb/*.epcb2` 每行一条 JSON 记录 | `eprj3-intro.md`（客户端自带） |

## 板框图元落盘格式（实测样本）

文件：`examples/fridge_board/pcb/PCB1.epcb2`

```
{"type":"POLY","ticket":292,"id":"a523fec84804fe73"}||{"partitionId":"","groupId":0,"netName":"","layerId":11,"width":10,"path":["R",0,0,1417.3228,2834.6457,0,0],"locked":false,"zIndex":-1,"polyType":"NORMAL"}
```

`path` 后四个数即矩形 x,y,w,h（mil）：1417.3228 mil = 36 mm，2834.6457 mil = 72 mm，与真源一致。

## 完整实测流程

1. `open --headless true` → sessionId
2. invoke 创建工程（显式 projectName, fileFormat='eprj3'）→ projectUuid
3. `draw_board_frame.js`：openProject → waitForReady → createPcb → openDocument → waitForDocumentReady
   → createPolygon → Polyline.create(layer=11) → pcb_Document.save()
4. `session close` 清理
5. 从 `Documents/LCEDA-Pro/projects/` 定位工程，复制并核验 `layerId:11` 的 POLY 行

## 已知限制（如实）

- 当前只生成**名义矩形板框**（36×72 mm），未做 C2 磁铁避让孔、圆角、异形板框——需 C2/C5 决策后再补。
- `PCB1_1.epcb2` 为 createPcb 自动附带的空板（无板框图元）；下一版改用 createBoard 消除。
- 前端单位为 mil；若用户切换前端显示单位，不影响 API 写盘口径（API 恒为 mil）。
