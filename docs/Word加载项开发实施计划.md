# Word 加载项开发详细实施计划

依据：`docs/Word加载项技术路线落地方案.md`（合并版）　基线：Formula Studio V2.5.5　对象：`addin/FormulaStudio.WordAddin/`（C# VSTO 4，AnyCPU，.NET Framework 4.7.2）

> 说明：本计划按「任务 → 依赖 → 产出物 → 验收」组织，不给出人天/工期估算。加载项绝大部分代码在 V2.5.5 已落地并通过命令行编译；剩余工作集中在**装有 Word 的实机验证**与**可选增强（任务窗格）**，状态列已逐项标注。

---

## 1. 计划范围与目标

**范围**：Word 侧 VSTO 加载项的完整开发、构建、安装注册与验证。引擎服务（`app/service/*`）是既有依赖，不在本计划内重新开发。

**目标**（验收导向）：

1. 安装后 Word 出现"公式"选项卡（位于内置"视图"选项卡之后），两组 8 个入口可用。
2. LaTeX↔公式互转、打开公式编辑器插入均可用，插入结果为可继续编辑的 `oMath` 原生公式。
3. 引擎惰性启动、父进程看门、断线重连/重启、卸载清理全部生效。
4. 不破坏现有桌面版（unittest / ruff / compileall / `tools/verify_final_word.py` 全通过）。

> 修订（2026-12-16）：原计划的「识别 / 插入与互转 / 编辑 / 草稿 / 工具」五组已按需求收敛为「插入 / 工具」两组，识别与草稿功能从 Word 侧移除，公式编辑改为打开桌面版编辑器回写。详见文末「修订记录」。

**边界**：不支持 WPS、Word for Web/Mac/ARM64、32 位 Windows；任务窗格内嵌编辑器为可选增强，非 MVP。

---

## 2. 前置条件与开发环境

| 项 | 要求 | 说明 |
| --- | --- | --- |
| 构建工具 | Visual Studio 2022 + "Office/SharePoint 开发"工作负载 | 提供 VSTO targets / BuildTasks，`build.ps1` 用 `vswhere` 定位 MSBuild |
| 目标框架 | .NET Framework 4.7.2 / 4.8 | Win10 2004+ 自带 4.8 |
| Office 互操作 | Office 2013 PIA（GAC 15.0.0.0）+ `EmbedInteropTypes=true` | 不部署 Office PIA；32/64 位 Word 共用一份 DLL |
| VSTO 运行时 | VSTO 4 Runtime（v4R） | 加载项运行前提；安装器环境检查项 |
| 清单签名证书 | `CN=Formula Studio Add-in Build`（自签名，仅本机构建机） | `addin/build.ps1 -CreateCertificate` 创建/复用 |
| 实机验证 | 装有 Microsoft Word 2013/2016/365 的 Windows 10/11 x64 | 本机已装 Word 2013 x64（`C:\Program Files\Microsoft Office\Office15`，含 `MML2OMML.XSL`）；但本机 WPS 劫持 `Word.Application` ProgID，Word 自动化验证需先关闭 WPS。2016/M365 与 32 位 Word 另机 |
| 引擎产物 | `FormulaStudio.exe`（含 `--engine` 模式与模型） | 加载项通过 `LocateExecutable` 定位 |

---

## 3. 任务分解

状态图例：**已完成**（V2.5.5 代码内落地并编译通过）／**待实机验证**（代码就绪，待在本机 Word 2013 x64 上执行验证）／**待开发**（可选增强）。

### 3.1 VSTO 工程骨架

| 属性 | 内容 |
| --- | --- |
| 目标 | 建立可被 Word 加载的 VSTO 4 加载项工程 |
| 涉及文件 | `FormulaStudio.WordAddin.csproj`、`ThisAddIn.cs`、`ThisAddIn.Designer.cs`、`ThisAddIn.Designer.xml`、`Properties/AssemblyInfo.cs` |
| 关键实现点 | ① `ProjectTypeGuids` 标注 VSTO 项目；② `ApplicationVersion=2.5.5.0`、`LoadBehavior=3`；③ `EmbedInteropTypes=true` + GAC PIA HintPath（保证命令行可编译）；④ `ThisAddIn_Startup` 创建隐藏 `Control` 作 UI 线程调度器，初始化 `AddinController`；⑤ `CreateRibbonExtensibilityObject` 返回 Ribbon；⑥ `RequestComAddInAutomationService` 暴露 `addin.Object` |
| 产出物 | 可编译的 DLL 工程 + 程序集版本 2.5.5.0 |
| 验收 | MSBuild `Release|AnyCPU` 0 警告；程序集元数据与 `app/__version__` 一致 |
| 状态 | **已完成** |

### 3.2 线协议与引擎客户端

| 属性 | 内容 |
| --- | --- |
| 目标 | 与 `app/service/protocol.py` 逐字段对齐的帧编解码 + 命名管道客户端 |
| 涉及文件 | `Engine/Protocol.cs`、`Engine/EngineSession.cs`、`Engine/AddinLog.cs` |
| 关键实现点 | ① 帧格式 `[4 字节小端长度][UTF-8 JSON]`、`MaxFrame=16MB`；② 错误码与 `app/service/protocol.py` 一致；③ `NamedPipeClientStream` 异步连接 + 读线程；④ `hello` 握手（`protocol`/`addin_version`/`word` 校验）；⑤ 请求/响应用 `id` 关联、通知走 `Notification` 事件；⑥ 惰性拉起引擎 `--engine --pipe ... --parent-pid <word pid>`；⑦ 连接类错误重连 1 次 + 5 分钟内最多重启 2 次；⑧ `LocateExecutable` 支持 `FORMULA_STUDIO_ENGINE` 覆盖与逐级查找 |
| 产出物 | 与引擎可互通、可重连的客户端 |
| 验收 | `tools/verify_engine_pipe.py` 通过（hello / 转换 / 草稿 / 空闲退出） |
| 状态 | **已完成** |

### 3.3 Word 侧读写与插入

| 属性 | 内容 |
| --- | --- |
| 目标 | 选区文本/OMML 读写、MathML+RTF 剪贴板插入、撤销合并、剪贴板保护 |
| 涉及文件 | `Word/WordIntegration.cs`、`Word/ClipboardGuard.cs`（含 `FormulaPayload`） |
| 关键实现点 | ① `CanEdit` 检测无文档/只读/保护/无窗口并返回可读原因；② `SelectionText` 去段落符/单元格标记；③ `ExtractFormulas` 识别 `$...$`、`$$...$$`、`\(...\)`、`\[...\]` 或裸 LaTeX；④ `SelectionOmml` 用 `WordOpenXML` 取 `m:oMath`；⑤ `PasteBlocks` 多公式逐条各成一段；⑥ `FormulaPayload` 只给 `MathML`+`MathML Presentation`+RTF+纯文本，**不给 HTML**；⑦ `ClipboardGuard` 快照并尽力恢复；⑧ `RunUndo` 用 `UndoRecord` 合并一次撤销；⑨ 插入失败退化为"公式已在剪贴板" |
| 产出物 | 可插入可编辑原生公式、可恢复剪贴板的插入通道 |
| 验收 | `tools/test_addin.py` 插入后 OMML 结构含 `m:oMath`；`tools/verify_final_word.py` 10 剪贴板用例通过 |
| 状态 | **已完成**（剪贴板路径的实机粘贴待验证） |

### 3.4 命令层与 Ribbon

| 属性 | 内容 |
| --- | --- |
| 目标 | 两组 8 入口的 Ribbon + 全部命令实现 |
| 涉及文件 | `Ribbon/FormulaStudioRibbon.xml`、`Ribbon/FormulaStudioRibbon.cs`、`Commands/AddinController.cs` |
| 关键实现点 | ① 选项卡"公式"（`insertAfterMso="TabView"`）两组：插入（插入公式 / 选区 LaTeX 转公式 / 公式转 LaTeX）、工具（引擎状态 / 打开设置 / 环境诊断 / 修复加载项 / 关于）；② 回调全部 `public`（Word 经 IDispatch 调用），不跨 COM 边界抛异常；③ `AddinController` 纪律：引擎调用在后台线程、Word 对象模型经 `Post` 切回主线程；④ 「插入公式」打开桌面版编辑器（`--insert-mode --result <临时文件>`），轮询结果文件支持多次即时插入 + 关闭后落盘插入；⑤ 状态栏进度 + `getEnabled`/`getLabel` 动态刷新 |
| 产出物 | 完整可交互的"公式"选项卡 |
| 验收 | 每个按钮点击后行为与方案 §4 一致；插入/互转/工具全链路可用 |
| 状态 | **已完成**（实机 Ribbon 加载待验证） |

### 3.5 UI 对话框与自动化接口

| 属性 | 内容 |
| --- | --- |
| 目标 | 引擎状态/诊断展示 + Word 外脚本化驱动同一套命令 |
| 涉及文件 | `Ui/StatusForm.cs`、`Commands/AddinAutomation.cs` |
| 关键实现点 | ① `StatusForm` 展示引擎状态/诊断文本 + "重启引擎"按钮；② `AddinAutomation` 标 `[ComVisible]` + `AutoDual`，经 `addin.Object` 暴露 `Hello/HotkeyStatus/InsertLatex/SelectionToFormula/SelectionToLatex/InsertLast/SaveDraft/RestoreDraft/ExportDocx/Diagnostics/Restart`；③ 所有方法同步执行、异常统一转 `ERROR: …` |
| 产出物 | 可无界面回归验证的自动化入口 |
| 验收 | `tools/test_addin.py` 经 `addin.Object` 驱动命令成功 |
| 状态 | **已完成** |

### 3.6 构建与清单签名

| 属性 | 内容 |
| --- | --- |
| 目标 | 一键产出 DLL / `.dll.manifest` / `.vsto` 三元组 |
| 涉及文件 | `addin/build.ps1` |
| 关键实现点 | ① `vswhere` 定位 MSBuild（含 VS2022 Community 兜底）；② 默认 `Compile`（仅 DLL）；③ `-CreateCertificate` 创建/复用自签名清单证书后产出完整 VSTO；④ 输出 `bin\Release` 并列出 DLL/manifest/vsto 大小 |
| 产出物 | `FormulaStudio.WordAddin.dll` + `.dll.manifest` + `.vsto` + 两份 VSTO Utilities |
| 验收 | 产物含 `vstov4:customization → appAddIn loadBehavior="3"`，manifest 可被 `file:///…|vstolocal` 引用 |
| 状态 | **已完成** |

### 3.7 安装器集成

| 属性 | 内容 |
| --- | --- |
| 目标 | 单包安装：加载项文件 + HKCU 注册 + 环境检查 + 卸载清理 |
| 涉及文件 | `installer/FormulaStudio.iss` |
| 关键实现点 | ① `{app}\Addin` 部署 DLL/vsto/Utilities（`skipifsourcedoesntexist`）；② HKCU 注册键 `FriendlyName/Description/LoadBehavior=3/Manifest`；③ `GetAddinManifest` 把路径转 `file:///…|vstolocal`；④ `AddinPresent` 未构建加载项时不写死注册；⑤ `InitializeSetup` 检测 Word/VSTO/.NET 并提示（不阻断）；⑥ 卸载删注册键与文件、保留用户数据 |
| 产出物 | 一次装完的离线 Setup |
| 验收 | 全新机器安装后 Word 出现"公式"选项卡；卸载后注册键与加载项文件清除 |
| 状态 | **已完成**（实机安装卸载待验证） |

### 3.8 测试与实机验证

| 属性 | 内容 |
| --- | --- |
| 目标 | 无 Word 的协议回归 + 有 Word 的加载项回归 + 跨版本实机用例 |
| 涉及文件 | `tools/verify_engine_pipe.py`、`tools/test_addin.py`、`tools/verify_final_word.py` |
| 关键实现点 | ① 引擎协议回归（启动/hello/转换/草稿/空闲退出）；② `addin.Object` 驱动插入/互转/草稿/导出；③ 独立隐藏 Word 实例跑剪贴板/DOCX 基线并恢复剪贴板 |
| 产出物 | 通过报告 |
| 验收 | 见 §6 测试用例全部通过 |
| 状态 | 引擎/剪贴板回归**已完成**；`test_addin.py` **14/14 通过**；Ribbon 实机展示与跨版本用例**待验证** |

---

## 4. 依赖关系与执行顺序

```
3.1 工程骨架
   └─▶ 3.2 协议与引擎客户端 ──▶ 3.4 命令层与 Ribbon
   └─▶ 3.3 Word 侧读写与插入 ──┘          │
                                          ▼
                                     3.5 UI 与自动化
                                          │
                          ┌───────────────┼───────────────┐
                          ▼               ▼               ▼
                     3.6 构建        3.7 安装器        3.8 测试
                          └───────────────┴───────────────┘
                                          ▼
                                    实机验证（跨 Word 版本）
```

关键顺序约束：

1. 协议与引擎客户端（3.2）必须先于命令层（3.4），命令层所有引擎调用都依赖它。
2. Word 侧读写（3.3）必须先于命令层（3.4），插入/互转都依赖选区读写。
3. 构建（3.6）必须先于安装器（3.7），安装器打包 `bin\Release` 产物。
4. 实机验证是最后一道门槛，前置条件是构建 + 安装器 + 引擎产物三者齐备。

---

## 5. 里程碑

| 里程碑 | 达成标志 |
| --- | --- |
| M1 加载项可编译 | MSBuild Release 0 警告，产出 DLL/manifest/vsto |
| M2 引擎互通 | `tools/verify_engine_pipe.py` 全通过 |
| M3 插入/互转可用 | `tools/test_addin.py` 与剪贴板/DOCX 基线通过 |
| M4 安装即用 | Setup 安装后 Word 出现"公式"选项卡，各按钮可用 |
| M5 跨版本验收 | Word 2013 x86 / 2016 x64 / M365 x64 关键用例全通过 |
| M6（可选）任务窗格编辑 | Word 内嵌 MathLive 编辑器可编辑并写回（Phase 2） |

---

## 6. 测试与验证计划

### 6.1 自动化回归（无 Word 环境可跑）

| 用例 | 覆盖 |
| --- | --- |
| 帧编解码单测 | 合法/超限/非法长度/非 JSON/连接中断 |
| 协议错误码 | `BAD_REQUEST`/`UNKNOWN_METHOD`/`ENGINE_NOT_READY`/`MODEL_MISSING`/`CONVERT_FAILED` 等 |
| 引擎管道回归 | `hello`、双公式 `to_mathml`/`to_omml`、草稿读写清空、空闲退出 |
| 桌面版回归 | `unittest discover`、`ruff check`、`compileall`、`verify_final_word.py` |

### 6.2 加载项实机用例（必须有 Word，按方案 §6.3）

| # | 用例 | 期望 |
| --- | --- | --- |
| 1 | 冷启动加载 | Word 启动后出现"公式"选项卡（位于"视图"之后），不报错、不被禁用 |
| 2 | 插入公式 | 点「插入公式」打开桌面版编辑器，编辑后关闭（或点「插入到 Word」）→ 公式插入光标处为原生公式 |
| 3 | 选区 LaTeX→公式 | `$...$`/裸 LaTeX 替换为可编辑公式 |
| 4 | 公式→LaTeX | 选中 `oMath` → 替换为 LaTeX 文本 |
| 5 | 引擎崩溃恢复 | 手动结束引擎 → 下次操作自动重启且不丢文档 |
| 6 | Word 崩溃后引擎退出 | 关闭/杀 Word 后 10 s 内引擎退出 |
| 7 | 卸载清理 | 注册键与加载项文件清除，用户数据保留 |

### 6.3 兼容矩阵

| 环境 | 验证项 |
| --- | --- |
| Word 2013 x86 | 冷启动、MathML+RTF 粘贴、热键、32 位 Word 连 64 位引擎 |
| Word 2016/2019/2021 x64 | 同关键用例 |
| M365 当前通道 x64 | 同关键用例 + 通道更新回归 |
| Windows 11 x64 | 全新系统安装卸载 |

---

## 7. 风险与应对

| 风险 | 应对 |
| --- | --- |
| 本机 Word 2013 x64 可自测 Ribbon 加载与粘贴 | 在本机跑 §6.2 的 2013 x64 用例；2016/M365 与 32 位 Word 另机 |
| VSTO 清单签名强制要求证书 | `build.ps1 -CreateCertificate` 每台构建机复用/新建同名证书 |
| Word 2013 与 365 粘贴行为差异 | 固定 MathML+RTF、不给 HTML；两端实测优先 |
| 32 位 Word 连 64 位引擎 | AnyCPU 加载项 + 独立 x64 引擎，实机专项验证 |
| 加载项异常被 Word 禁用 | 全链路 try/catch + `RepairAddin` 重写 `LoadBehavior=3` 并清禁用列表 |
| 企业策略禁未签名加载项 | 按不支持处理，部署文档说明需签名+白名单 |
| 热键与桌面版互斥 | 一次性提示 + 一键打开设置 |

---

## 8. 交付物清单

| 交付物 | 位置 |
| --- | --- |
| 加载项 DLL / manifest / vsto | `addin/FormulaStudio.WordAddin/bin/Release/` |
| 加载项源码 | `addin/FormulaStudio.WordAddin/`（ThisAddIn、Engine、Commands、Word、Ribbon、Ui） |
| 构建脚本 | `addin/build.ps1` |
| 安装器 | `dist/交付包/FormulaStudio-2.5.5-Windows-x64-Offline-Setup.exe` |
| 引擎协议回归 | `tools/verify_engine_pipe.py` |
| 加载项回归 | `tools/test_addin.py` |
| 实机验证记录 | `docs/` 下新增实测 JSON/MD |

---

## 9. 验收标准（最终）

1. 全新 Windows 10 2004+ x64 机器跑一个 Setup 完成安装，Word 出现"公式"选项卡，无需装 Python。
2. Word 2013 x86 / 2016 x64 / M365 x64 各通过 §6.2 关键用例，插入结果为可继续编辑的原生公式（非图片、非文本）。
3. 手动结束引擎后下一次操作自动恢复，不丢当前文档内容。
4. 关闭/崩溃 Word 后 10 s 内引擎进程退出。
5. 卸载后注册键与加载项文件清除，`%LOCALAPPDATA%\FormulaStudio` 保留。
6. 桌面版回归全通过，`FormulaStudio.spec` 构建产物与 V2.5.5 行为一致。

---

## 10. 修订记录（2026-12-16）

本轮迭代按实际开发过程对原计划做出以下修订，原「五组 20 入口」蓝图已收敛为「两组 8 入口」：

| # | 修订项 | 说明 |
| --- | --- | --- |
| 1 | 选项卡位置 | `insertAfterMso` 由 `TabHome` 改为 `TabView`，自定义「公式」选项卡紧跟内置「视图」之后 |
| 2 | Ribbon 收敛为两组 | 删除「识别」（截图/粘贴图片/打开图片/插入上次）、「草稿」、「编辑」组，以及「插入剪贴板公式」「导出 DOCX」；最终保留「插入」（插入公式、选区 LaTeX 转公式、公式转 LaTeX）与「工具」（引擎状态、打开设置、环境诊断、修复加载项、关于） |
| 3 | 插入公式改为打开桌面编辑器 | 「打开公式编辑器」原依赖桌面版 `FormulaStudio.exe`，在开发机布局下报「找不到 FormulaStudio.exe」；改为 `InsertFormula()` 定位桌面版 exe 后以 `--insert-mode --result <临时文件>` 启动编辑器，轮询结果文件支持**多次即时插入**（编辑器内「插入到 Word」按钮）+ **关闭后落盘插入** |
| 4 | 定位桌面版 exe 修复 | `.NET` 影子复制导致 `Assembly.Location` 指向 `%LOCALAPPDATA%\assembly\dl3`，改用注册表 `HKCU\...\Word\Addins\FormulaStudio.WordAddin` 的 `Manifest` 反查真实安装目录后逐级查找 exe |
| 5 | 桌面编辑器增强 | 插入模式新增「插入到 Word」按钮（不关窗直接插入）；关闭时弹「关闭后插入公式到 Word 光标处」确认框并带「下次不再提示」；符号面板按钮由悬停开菜单改为点击开菜单 |
| 6 | 系统设置新增「注册 Word 加载项」 | 桌面版设置中心新增按钮，写 HKCU 注册表（FriendlyName/Description/LoadBehavior=3/Manifest），自动查找 `{app}\Addin` 或开发版 `addin\...\bin\Release` 的 `.vsto` |
| 7 | 桌面版 OCR 报错修复 | 移除 `app/ocr/service.py` 中硬性 `import torchvision` 检查（transformers 4.53.3 用 PIL/numpy 做预处理、onnxruntime 推理，无需 torch/torchvision），同步移除 `app/service/engine.py` 的软检查 |
| 8 | 模型注入提醒 | PyInstaller `--clean` 重建会清空 `dist\FormulaStudio`，需重建后重跑 `tools\stage_standalone.py` 重新注入模型/说明书/许可，否则桌面版报「pix2text 本地模型未部署」 |
| 9 | 符号/模板菜单（已撤销） | 曾把全部符号分类（401 按钮）经 `tools/gen_ribbon_symbols.py` 整合进 Ribbon；因生成器 ID 重复（82 个）导致 Word 静默丢弃整个选项卡，修复后按用户要求**回复到简洁两组**。脚本与 `InsertSymbol`/`OnInsertSymbol` 代码保留备用 |

验证基线：`tools/test_addin.py` 14/14 通过（插入公式 MathML+RTF 剪贴板通道、选区互转、公式转 LaTeX、多行插入、导出 DOCX、环境诊断、引擎重启、空闲退出）。
