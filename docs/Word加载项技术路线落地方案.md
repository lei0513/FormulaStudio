# Word 加载项技术路线落地方案（VSTO / COM 加载项 + 命名管道调用现有 Python 引擎）

日期：2026-12-15　基线：Formula Studio V2.5.5（`app/__init__.py`）　路线：第一条（VSTO 加载项 + 命名管道 + 现有 Python 引擎）

## 目标与 MathType 对标

目标是像 MathType 一样：装一次 → Word 功能区多一个"公式"选项卡 → 点按钮调出公式编辑 → 以可继续编辑的 Word 原生公式写回正文。对标关系：

| MathType 体验 | Formula Studio 对应实现 |
| --- | --- |
| Word 功能区多一个选项卡 | 新增自定义选项卡"公式"（`addin/.../Ribbon/FormulaStudioRibbon.xml`，`insertAfterMso="TabView"`） |
| 点按钮打开公式编辑器 | 「插入公式」→ 打开 Formula Studio 桌面编辑器（`--insert-mode`），编辑后回写 Word |
| 把公式写回 Word 正文 | MathML + RTF 剪贴板粘贴，得到可继续编辑的 `oMath` 原生公式 |
| 编辑器内直接插入 | 编辑器内「插入到 Word」按钮，不关窗即时插入；关闭时再落盘插入并确认提示 |
| LaTeX 与公式双向转换 | 「插入」组：选区 LaTeX↔公式 |
| 装一次、自动注册、可卸载 | 单一 Inno Setup 安装器完成文件、HKCU 注册、卸载清理；桌面版设置中心可一键「注册 Word 加载项」 |

明确边界：不承诺 MathType OLE 对象兼容、不兼容旧 MathType 对象格式；不支持 WPS、Word for Web、Mac、Word ARM64；识别正确率需人工核对（详见 `README.md` 与 `docs/独立软件兼容性与交付报告.md`）。

## 0. 结论摘要

- 不重写识别与转换逻辑。现有 EXE 增加一个 `--engine` 服务模式（无主窗口、仅管道 + 截图浮层），Word 侧新增 VSTO 加载项作为客户端，两者用**命名管道 + 长度前缀 JSON** 通信。
- 引擎保持 x64 独立进程，加载项为 AnyCPU 托管程序，因此 32 位 Word 与 64 位 Word 都能用同一套安装包。
- 两项实现选择已定稿：全局热键由引擎独占（复用现有 `app/hotkey.py` 与截图浮层）；插入只走已验证的 MathML + RTF 剪贴板，`Range.InsertXML` 不做（见 §3.5、§4.2、§9）。
- 安装包沿用现有 Inno Setup 单包（引擎约 3.4 GB + 加载项 < 5 MB），一次装完：文件、HKCU 注册表、VSTO 运行时检测、卸载清理都在同一个 Setup 里完成。
- 无代码签名已按「不签名」定稿（软件以作者自用为主、小范围共享给周边人，不计划大规模推广）：安装器与加载项会遇到 SmartScreen / Office "未知发布者" 提示，方案给出逐场景的提示文案、自助处理步骤与修复入口，但不承诺零提示（见 §5.5、§9）。
- 主要工作量在"文档侧插入通道与兼容性实测"，而不是通信本身：全量约 **60–80 人天**，MVP（截图→插入、选区互转、草稿、安装）约 **25–32 人天**（见 §8）。

## 1. 总体架构

```
Word 2013/2016/365 (x86 或 x64)
┌──────────────────────────────────────────────┐
│ FormulaStudio.WordAddin (VSTO 4, AnyCPU)     │
│  Ribbon XML / 命令处理 / 选区读写 / 剪贴板   │
│  PipeClient (NamedPipeClientStream + JSON)   │
└───────────────┬──────────────────────────────┘
                │ \\.\pipe\FormulaStudio-<SID>-v1
                │ 长度前缀 JSON（请求/响应/通知）
┌───────────────┴──────────────────────────────┐
│ FormulaStudio.exe --engine --pipe ...        │
│  QApplication（无主窗口，不创建 WebEngine）  │
│  ServiceWindow：全局热键 + 截图浮层          │
│  Dispatch：ocr / convert / draft / settings  │
│  app/ocr/service.py、app/converters/core.py  │
│  app/drafts.py、app/settings.py              │
└──────────────────────────────────────────────┘
```

设计原则：

1. **引擎是能力唯一的实现处**。加载项只做 Word 侧的事（Ribbon、选区、插入、剪贴板保护），不复制任何 LaTeX/OMML 逻辑。
2. **引擎可选、可重启、可缺席**。引擎不可用时加载项必须仍能加载，并给出可执行的提示；桌面程序（现有 UI）完全不受影响。
3. **沿用已验证的 Word 粘贴路径**。现有 `app/clipboard.py` 已确认"不向剪贴板提供 HTML，只给 MathML + RTF"这一结论对 Word 2013 有效（`app/clipboard.py:39-41`），加载项插入遵循同一约束。

## 2. 进程通信设计

### 2.1 传输与帧格式

- 传输：Windows 命名管道，名称 `\\.\pipe\FormulaStudio-{用户SID}-v1`。用户 SID 隔离多用户；不监听网络端口，因此没有防火墙弹窗与端口冲突。
- 帧：`[4 字节小端长度][UTF-8 JSON]`，单帧上限 16 MB（只承载文本/元数据，图片走临时文件，见 §2.3）。
- 三消息类型：
  - 请求：`{"id":"<uuid>","method":"ocr.recognize","params":{...}}`
  - 响应：`{"id":"<uuid>","ok":true,"result":{...}}` 或 `{"id":"<uuid>","ok":false,"error":{"code":"...","message":"...","detail":"..."}}`
  - 通知：`{"event":"ocr.progress","data":{"stage":"model_load","index":0,"total":1}}`（无 `id`，按连接广播）
- 所有耗时方法都带 `request_id` 写进 `%LOCALAPPDATA%\FormulaStudio\logs\app.log`，便于把 Word 侧报错与引擎日志对上。

### 2.2 方法表

| 方法 | 参数 | 返回 | 复用现有实现 |
| --- | --- | --- | --- |
| `hello` | `protocol`、`addin_version`、`word_version`、`word_bitness`、`locale` | `engine_version`、`protocol`、`features[]`、`model_ready`、`device`、`data_dir` | 新写；读 `app.__version__`、`app.diagnostics.compatibility_report` 片段 |
| `ping` | — | `{"alive":true}` | 新写 |
| `ocr.recognize` | `image_path`、`multi`、`device` | `blocks:[{latex, box}]`、`notices[]` | `app/ocr/service.py:142 recognize`、`:175 recognize_many`、`app/ocr/results.py:4 formula_blocks` |
| `convert.to_mathml` | `formulas[]`、`font` | `mathml[]`、`rtf_base64[]` | `app/clipboard.py:6 mathml_document`、`app/math_rtf.py:14 math_rtf`（均不依赖 Qt） |
| `convert.to_omml` | `formulas[]`、`font` | `omml[]` | `app/converters/core.py:126 latex_to_omml`、`app/word_export.py:5 font_omml` |
| `convert.from_omml` | `omml` | `latex` | `app/converters/core.py:138 omml_to_latex` |
| `export.docx` | `formulas[]`、`font`、`path` | `path`、`count` | `app/word_export.py:24 export_docx` |
| `draft.load` / `draft.save` / `draft.clear` | `slot: editing\|ocr\|previous`、`text?` | `text` | `app/drafts.py:6 load_draft`、`:19 save_draft`；槽位映射见 §4.4 |
| `settings.get` / `settings.set` | 键值（白名单同 `app/settings.py:12`） | 生效值 + 警告 | `app/settings.py:9 Settings`（原子写、非法值回退） |
| `diagnostics.get` | `model_dir?` | `compatibility_report` | `app/diagnostics.py:88` |
| `hotkey.status` | — | `registered`、`text`、`detail` | `app/hotkey.py:50 register`、`:72 ForcedHotkey` |
| `engine.shutdown` | — | — | 新写（卸载/重启用） |
| `cancel` | `id` | `{"canceled":true}` | 新写（见 §2.4） |

`convert.*` 与 `export.docx` 只暴露现有函数；`latex_to_mathml` 的结构校验（`app/converters/core.py:111-116`）与错误文案原样透传，加载项直接展示，不重写错误语义。

### 2.3 图片通道

- 图片一律走临时文件：加载项把 PNG 写到 `%LOCALAPPDATA%\FormulaStudio\ipc\{uuid}.png`，`ocr.recognize` 只传路径；引擎读完即删，响应里回 `consumed:true`。
- 原因：截图 PNG 常见 2–20 MB，base64 再放大约 33%，会让管道帧逼近上限，也避免一次调用占用两倍内存。
- 引擎启动时清理 `ipc\*.png` 中超过 1 小时的残留（防止 Word 崩溃留下垃圾）。

### 2.4 并发、超时、取消

- 引擎侧：管道连接线程与 OCR 工作线程分离。OCR 用单并发队列（`max_queue=2`），超出返回 `BUSY`；ONNX 推理不可中断，`cancel` 的语义是"丢弃结果、不再写回"，必须在文档里写清楚。
- 加载项侧全部异步（`Task.Run` + `await`），Word UI 线程不阻塞；OCR 期间用 `Application.StatusBar` 显示"正在识别第 n/m 行…"。
- 超时：连接 2 s，`hello` 3 s，`convert.*` 10 s，`export.docx` 15 s，`ocr.recognize` 60 s（首次 CUDA 初始化与冷启动 CPU 模型需要余量）；超时后提示"引擎无响应，可在设置中查看诊断"。
- 多 Word 进程（少见但可能：不同会话/不同用户）各自连接同一管道名；引擎接受最多 4 个连接，OCR 仍串行。不同 Windows 用户因 SID 不同天然隔离。

### 2.5 安全

- 管道安全描述符：仅当前用户 + SYSTEM 可读写；客户端与引擎同用户，不需要提升权限。
- 不开放 TCP/HTTP；不接受远程连接；不执行客户端传来的任意命令（`settings.set` 只接受白名单键；图片路径必须存在，`export.docx` 的 `path` 必须是绝对路径且父目录存在，这两个路径都由用户在本机操作产生）。
- 引擎不加载任何插件/脚本；`export.docx` 的 `path` 由加载项保存对话框产生，引擎只做写入。

## 3. 进程生命周期设计

### 3.1 启动（惰性 + 单实例）

```
用户点击 Ribbon / 触发热键
   → TryConnect(pipe, timeout=200ms)
       ├─ 成功 → hello 握手
       └─ 失败 → CreateProcess("FormulaStudio.exe --engine --pipe <name> --parent-pid <word pid>")
                 → 等管道出现（最多 10 s，期间 Ribbon 显示"正在启动引擎…"）
                 → hello 握手
```

- `--engine` 模式在 `main.py:9` 的参数解析处分流，**不创建 MainWindow、不加载 WebEngine**；只创建 `QApplication` + 隐藏 `ServiceWindow`（用于 `RegisterHotKey` 的 hwnd 与截图浮层）。
- 单实例：命名互斥体 `Local\FormulaStudio-Engine-v1`。已存在互斥体但管道未出现时，等待而不是再启动一个。
- 启动参数带 `--parent-pid`：引擎起一个看门线程 `OpenProcess + WaitForSingleObject`，Word 退出（含崩溃）后 5 s 内自行退出，避免孤儿进程。
- 不在 Word 启动时自动拉起引擎（避免不用识别的用户白付 300–600 MB 内存与冷启动时间）；Ribbon 只做轻量初始化。

### 3.2 预热与空闲回收

- 首次 `hello` 后引擎后台预热模型（进度通过 `ocr.progress: model_load` 通知），`model_ready=false` 时 Ribbon 显示"模型加载中"。
- 空闲卸载：默认 10 分钟无请求释放 ONNX 会话与 processor（保留进程，内存回到 ~100 MB）；下次识别重新加载（CPU 冷启动约 8 s，CUDA 约 1 s，见兼容性报告实测）。
- 进程退出：Word 断开连接后等 5 s 仍无新连接则退出；即使 Word 未关闭，连续 30 分钟无请求也退出（下次点击再拉起）。两个阈值都进 `settings.json`（`engine_idle_exit_minutes`、`engine_unload_minutes`），设置中心可见。

### 3.3 异常、重连、日志

- 加载项检测到断管：静默重连 1 次；仍失败则自动重启引擎 1 次（5 分钟内最多 2 次），再失败就在 Ribbon 上显示"引擎异常 · 点击查看日志"，不弹模态框打断写作。
- 加载项所有 COM 回调包 try/catch，异常写 `%LOCALAPPDATA%\FormulaStudio\logs\addin.log`，跨 COM 边界不抛异常（避免 Word 把加载项标记为"导致崩溃"后禁用）。
- 连续两次插入失败时，自动退化为"复制到剪贴板 + 提示手动 Ctrl+V"，保证用户至少拿到结果。

### 3.4 与桌面程序并存

- 两者共用 `%LOCALAPPDATA%\FormulaStudio\settings.json`（`app/runtime.py:11 user_data_dir`）。写操作走 `Settings.save()` 的临时文件 + 原子替换；引擎写入前比对 mtime，发现外部修改先重读，避免互相覆盖。
- 版本不匹配：`hello.protocol` 与 `addin_version` 不符时，加载项提示"引擎版本过旧，请重新运行安装程序"，并禁用插入类命令（只保留打开编辑器）。
- 升级/卸载时 Word 必须关闭：加载项 DLL 与引擎 EXE 都被占用，由 Inno `CloseApplications=yes`（`installer/FormulaStudio.iss:20`）处理；卸载前先发 `engine.shutdown`，失败再按进程名结束 `FormulaStudio.exe`（仅限 `--engine` 实例，用命令行判断，不误杀桌面程序）。

### 3.5 热键与截图归属（关键决策）

| 方案 | 说明 | 结论 |
| --- | --- | --- |
| A. 引擎注册全局热键 | 引擎持有 `Ctrl+Alt+Z`，截图 → 识别 → 通过通知让加载项插入到 Word 当前光标；复用 `app/hotkey.py` 的冲突检测与"强制占用"钩子 | **已定稿采用** |
| B. 加载项注册全局热键 | 加载项进程内 `RegisterHotKey`，仍需自己实现浮层与截图 | 不采用：与 A、桌面程序互斥抢同一组合键，且浮层与截图代码重复 |
| C. 只保留 Ribbon 按钮 | 无全局热键，Word 内用 Ribbon 快捷键提示（KeyTip）触发 | 不采用：Ribbon 按钮始终保留，但不作为热键的替代方案 |

决策理由：个人自用与小范围共享优先取已验证、维护成本低的路径。方案 A 直接复用 `app/hotkey.py`、`app/ui/main.py:37 Capture` 与 `:484 start_capture` 的全部现有逻辑（含冲突检测、强制占用钩子、截图后自动识别），不需要在加载项里再实现一套屏幕捕获；代价只是"桌面程序与引擎二者只能有一个占用该组合键"，用一次性提示即可解释。

方案 A 的细节：

- 引擎是唯一注册者；同一时刻桌面程序与引擎只能有一个占用该组合键。冲突时（`RegisterHotKey` 返回 1409）加载项显示一次非模态提示："快捷键被 Formula Studio 桌面版占用，可改用其他组合键、勾选强制占用，或关闭桌面版"，并给"打开设置"按钮（打开桌面设置页）。
- 截图浮层沿用 `app/ui/main.py:37 Capture` 与 `:484 start_capture` 的"先隐藏窗口、再覆盖全屏"流程；引擎模式下没有主窗口可隐藏，行为退化为纯屏幕截图，正好符合"在 Word/PDF/网页里截公式"的场景。
- 截图完成后引擎直接识别，把 `blocks[]` 通知已连接的加载项；加载项把公式插入当前 Selection。若无连接（用户没开 Word），引擎设置剪贴板并写 `ocr_draft.tex`，托盘气泡提示——与现有桌面行为一致。
- 热键默认值仍是 `Ctrl+Alt+Z`；"Word 中使用全局热键"作为加载项设置项，默认开启（用户可关，关闭后不常驻引擎）。

## 4. Ribbon 入口与现有能力映射

> **修订（2026-12-16）**：本节的五组蓝图已按需求收敛为**两组**——「插入」与「工具」。原「识别」「编辑」「草稿」组及其入口、以及「插入剪贴板公式」「导出 DOCX」均已从 Word 侧移除；公式编辑改为「插入公式」打开桌面版编辑器（`--insert-mode`）回写。下文 §4.1–§4.4 为历史蓝图，保留作设计参考，最终实现以 §4.5 工具组 + 下方「最终 Ribbon 结构」为准。

最终 Ribbon 结构（`insertAfterMso="TabView"`）：

| 组 | 入口 | 行为 |
| --- | --- | --- |
| 插入 | 插入公式 | 定位桌面版 exe → `--insert-mode --result <临时文件>` 启动编辑器 → 轮询结果文件：编辑器内「插入到 Word」即时插入，关闭后落盘插入 |
| 插入 | 选区 LaTeX 转公式 | 选中 `$...$`/裸 LaTeX → `convert.to_mathml` → 替换为 Word 原生公式 |
| 插入 | 公式转 LaTeX | 选中 `oMath` → `convert.from_omml` → 替换为 LaTeX 文本 |
| 工具 | 引擎状态 / 打开设置 / 环境诊断 / 修复加载项 / 关于 | 与 §4.5 一致 |

所有耗时操作走异步 + 状态栏进度。

### 4.1 识别组

| 入口 | 行为 | 复用 | 新增 |
| --- | --- | --- | --- |
| 截图识别（`Ctrl+Alt+Z`） | 引擎浮层截图 → 自动识别 → 结果回到加载项 | `ui/main.py:484`、`ocr/service.py:142/175` | 结果通知与插入（§4.6） |
| 粘贴图片识别 | 读剪贴板图片 → 临时 PNG → `ocr.recognize` | `ui/main.py:467 paste_image`、`service.py:77 normalize_image` | 加载项读剪贴板（`Clipboard.GetImage`），不再由引擎抢剪贴板 |
| 打开图片识别 | 文件对话框 → 临时 PNG → 识别 | `ui/main.py:463 open_image` | 文件选择 |
| 识别并插入 | 截图 → 识别 → 直接插入光标处（默认动作） | 同上 | 合并为一个命令，少一次点击 |

多行结果：`recognize_many` 返回 `blocks[]`，加载项按顺序**逐条**插入（每条一段、单独一次粘贴），而不是把整个 `mtable` 一次粘进去——现有桌面版多公式复制是 `mtable` 布局，粘到 Word 是一个"公式阵列"，在正文里排版不自然。

### 4.2 插入与互转组

| 入口 | 行为 | 复用 |
| --- | --- | --- |
| 选区 LaTeX 转公式 | 选中 `$...$`、`\(...\)`、`\[...\]` 或裸 LaTeX 文本 → 逐条 `convert.to_mathml` → 替换为 Word 原生公式；失败时保留原文并提示具体错误 | `converters/core.py:89`、`results.py:4` |
| 公式转 LaTeX | 选中 Word 公式 → `Range.WordOpenXML` 取 `m:oMath` → `convert.from_omml` → 插入 LaTeX 文本（可加 `$...$` 开关） | `converters/core.py:138`、`app/word_export.py` 的命名空间常量 |
| 插入剪贴板公式 | 剪贴板是 LaTeX/MathML → 转换后插入 | 同上 |
| 插入上次识别结果 | 内存中最近一次 `ocr.recognize` 结果；失效则读 `ocr_draft.tex` | `app/drafts.py` |
| 更多导出… | 弹出"打开桌面编辑器"（SVG/PNG 依赖 Qt WebEngine 的 MathJax 渲染，不在无头引擎里做） | `ui/main.py:375 export_formula` |
| 导出 DOCX | 保存对话框 → `export.docx` | `word_export.py:24` |

插入通道（已定稿）：

1. **MathML + RTF 剪贴板粘贴**（唯一实现路径）。加载项用 `DataObject` 写入注册格式 `MathML`（UTF-8 内存流）+ `Rich Text Format` + 纯文本 LaTeX 兜底，再 `Selection.PasteAndFormat(wdFormatOriginalFormatting)`。该组合已在 Word 15.0 上通过 10 个剪贴板用例，且明确不提供 HTML（避免 Word 2013 优先选择 HTML 导致空公式）。定稿理由：个人自用、小范围共享，优先取已验证、维护成本低的路径；剪贴板方案的副作用（临时占用剪贴板、需要保护与恢复）可控。
2. **`Range.InsertXML` + 包装后的 OMML：本次不做**，仅作为以后的可选项记录。它需要在 2013/2016/365 三个版本上重新验证 WordprocessingML 片段的接受度，收益（减少剪贴板副作用、提升多公式速度）在当前使用规模下抵不上验证与维护成本；若将来出现大规模批量插入需求，再单独立项评估。
3. 剪贴板保护：粘贴前后用 `IDataObject` 快照并尽力恢复（RTF/HTML/图片/文本）；恢复失败的格式如实记日志，不阻塞插入。多公式插入用 `Application.UndoRecord` 的 `StartCustomRecord/EndCustomRecord` 合成一次可撤销操作（Word 2010+ 支持）。

### 4.3 编辑组

| 入口 | 行为 | 说明 |
| --- | --- | --- |
| 打开公式编辑器 | 启动现有桌面程序，新增 `--latex-file <临时文件>` 把当前选区公式带过去；用户编辑完可复制回 Word | 成本最低，MVP 采用 |
| 在任务窗格编辑（Phase 2） | 任务窗格内嵌 WebView2，加载 `assets/editor.html` + MathLive，双向同步后插入 | 需 WebView2 宿主与 JS 桥，约 12–18 人天，非 MVP |

任务窗格边界：WebView2 运行时在 Win10 需检测（Office 365 C2R 通常已装，Win11 自带）；缺失时回落"打开桌面编辑器"。

### 4.4 草稿组

| 入口 | 行为 | 映射 |
| --- | --- | --- |
| 恢复编辑草稿 | 读 `draft.tex`，内容作为公式插入或转到编辑器 | `drafts.py` |
| 恢复识别草稿 | 读 `ocr_draft.tex`，同样是 LaTeX 文本 | `drafts.py` |
| 保存当前公式为草稿 | 选中公式 → OMML→LaTeX → 写 `draft.tex`（覆盖前确认） | `drafts.py` + `omml_to_latex` |
| 清空草稿 | 三个槽位分别确认后清空 | `drafts.py` |

现有草稿是三个固定单槽文件（`README.md:54`），加载项沿用这个语义并在覆盖前二次确认；多文档多槽位不在本方案范围。

### 4.5 设置与工具组

| 入口 | 行为 |
| --- | --- |
| 引擎状态 | 显示版本/协议/模型/设备/热键状态；断线时可"重启引擎" |
| 打开设置 | 打开桌面程序设置页（复用现有设置中心，避免两套设置 UI） |
| 环境诊断 | `diagnostics.get` 摘要 + "复制完整 JSON" |
| 修复加载项 | 重写 `LoadBehavior=3`、清理 Word 禁用列表（§5.5） |
| 关于 | 版本、作者、许可说明 |

### 4.6 插入结果的通知协议

```json
{"event":"ocr.result","data":{
  "blocks":[{"latex":"x^{2}+1","mathml":"<math ...>","rtf_base64":"..."}],
  "source":"hotkey","capture_id":"..."}}
```

加载项收到后：保存当前选区引用 → 逐条插入 → 若插入抛错则整批退化为剪贴板 + 提示。用户在识别期间切换文档时，插入前校验 `Selection.Document` 仍是同一文档，否则插入到"当前活动文档"并提示一句。

## 5. 安装包：一次装完

### 5.1 交付物组成（单个 Setup EXE）

| 内容 | 大小（估） | 来源 |
| --- | --- | --- |
| 引擎文件（现有 `dist/FormulaStudio`，含模型与 CUDA 运行库） | ~3.45 GB | `FormulaStudio.spec` 现有产物 |
| VSTO 加载项（`FormulaStudio.WordAddin.dll`、`.vsto`、`.dll.manifest`、图标） | < 5 MB | 新增 C# 工程 |
| VSTO 4 运行时离线包（`vstor_redist.exe`，仅在前置缺失时使用） | ~40 MB | 微软官方再分发 |
| 安装逻辑（检测、注册、修复、卸载） | — | `installer/FormulaStudio.iss` 扩展 |

### 5.2 注册表与 32/64 位 Office 适配

- 加载项注册键（VSTO，与 Office 位数无关）：
  `HKCU\Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin`
  - `FriendlyName` = "Formula Studio 公式工具"
  - `Description` = "截图识别、LaTeX 与 Word 原生公式互转"
  - `LoadBehavior` = 3（`DWORD`）
  - `Manifest` = `file:///<安装目录>/Addin/FormulaStudio.WordAddin.vsto|vstolocal`（正斜杠，安装时由 Inno `[Code]` 把 `{app}` 转成 URL）
- 32/64 位说明：`HKCU\Software\Microsoft\Office` 不被 WOW64 重定向，32 位与 64 位 Word 读同一键，因此**默认按用户安装只需写一份**。
- 若提供"为所有用户安装"（实验室场景）：改到 `HKLM`，必须同时写 `HKLM\Software\Microsoft\Office\Word\Addins\...` 与 `HKLM\Software\WOW6432Node\Microsoft\Office\Word\Addins\...`，且需要管理员权限；默认安装不使用此模式（`installer/FormulaStudio.iss:10` 保持 `PrivilegesRequired=lowest`）。
- 加载项本身 AnyCPU、`Embed Interop Types=true`，不部署 Office PIA，因此 32/64 位 Word 共用同一份 DLL；引擎是独立 x64 进程，不受 Word 位数影响（这是本路线相对进程内 COM 插件的核心优势）。
- 卸载：删除上述键 + 加载项文件；不删除 `%LOCALAPPDATA%\FormulaStudio`（设置/草稿/日志），与现有卸载策略一致（`docs/独立软件兼容性与交付报告.md:57`）。

### 5.3 前置检查与安装顺序

Inno Setup 增加"环境检查"页与对应检查逻辑（只读，不自动改 Office 配置）：

| 检查项 | 读取位置 | 不满足时 |
| --- | --- | --- |
| Word 版本 15.0/16.0 | `HKCR\Word.Application\CurVer` + `App Paths\WINWORD.EXE`（`app/word_com.py:24` 已有同类探测） | 提示"仅支持 Word 2013 及以上"，仍允许安装（桌面程序可单独用） |
| Office 位数 | `HKLM\SOFTWARE\Microsoft\Office\ClickToRun\Configuration\Platform`，无则看 `Program Files (x86)` | 仅展示，不阻断 |
| VSTO 4 运行时 | `HKLM\SOFTWARE\Microsoft\VSTO Runtime Setup\v4R\Version`（同时查 `WOW6432Node`） | 提示并可选安装随包 `vstor_redist.exe /quiet /norestart`（需提升，见下） |
| .NET Framework 4.8 | `HKLM\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full\Release` ≥ 528040 | Win10 2004+ 自带；缺失则提示 |
| 磁盘空间 | 安装目录所在卷 ≥ 6 GB | 阻断并说明 |
| WebView2（仅 Phase 2） | `HKLM\...\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}` | 缺失则禁用任务窗格入口 |

- 权限策略：主安装保持按用户、免管理员；只有"安装 VSTO 运行时"这一步需要提升。用 `PrivilegesRequiredOverridesAllowed=dialog` 让需要时弹 UAC，其余步骤不提升。
- 安装顺序：检查 → 复制引擎与加载项 → 注册表 → （可选）VSTO 运行时 → 快捷方式 → 自检。自检 = 启动 `FormulaStudio.exe --diagnose-json` 读取 `editor_ready`、模型文件、`office_xsl`，并调用 `WordAddin` 的 `hello`；结果显示在安装完成页（失败可复制详情）。
- 静默安装：`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=`（与 `tools/test_installer.py:19` 现有用法一致），便于批量部署与回归。

### 5.4 升级与卸载

- 同一 `AppId` 原地升级；版本号取自 `app.__version__`（`tools/build_release.py` 现有机制），加载项程序集版本与引擎协议版本一并写入 `hello` 校验。
- 升级前若 Word/引擎在运行：`CloseApplications=yes` 触发 Restart Manager 提示关闭；卸载前额外发送 `engine.shutdown`。
- 卸载后删除注册表键、加载项与引擎文件；保留用户数据；`unins000.exe /VERYSILENT` 已由 `tools/test_installer.py` 覆盖，扩展该脚本检查注册表键是否清除。

### 5.5 无签名情况下的信任提示处理

现实约束（沿用 `README.md:79`、`docs/独立软件兼容性与交付报告.md:128`，并在 §9 定稿）：安装器、EXE 与加载项均不签名，方案不改变这一事实，只做"可预期、可自助修复"。

| 场景 | 表现 | 处理 |
| --- | --- | --- |
| 下载/首次运行安装器 | SmartScreen"Windows 已保护你的电脑" | 安装说明写明"更多信息 → 仍要运行"；官网/说明页公布 SHA-256，用户可先校验；文件名带版本号便于识别 |
| UAC（仅装 VSTO 运行时） | "未知发布者" | 说明该步骤用途；不需要时可跳过（Office 365 通常已带 VSTO 运行时） |
| Word 首次加载加载项 | 功能区正常出现，但"文件→选项→加载项→COM 加载项"里显示"未知发布者" | 属正常表现，不影响加载；文档中说明这是未签名导致 |
| Word 提示"此加载项导致 Word 崩溃/已被禁用" | 加载项进入禁用列表 | 修复入口：重设 `LoadBehavior=3`，删除 `HKCU\Software\Microsoft\Office\{15.0|16.0}\Word\Resiliency\DisabledItems` 与 `...\Startup\DisabledItems` 中相关项；Ribbon"修复加载项"与安装器修复模式都调用同一脚本 |
| 企业策略"仅加载已签名加载项"/阻止未托管加载项 | 加载项完全不加载，且上述修复无效 | 已定稿不签名，此场景按不支持处理；部署文档中明确说明需签名与企业白名单才能启用 |
| 杀毒软件误报（PyInstaller 常见） | 安装或启动被拦截 | 提交误报、提供哈希与源码包；签名可显著缓解 |
| Word 安全模式（按住 Ctrl 启动） | 加载项不加载 | 正常现象，文档说明 |

决策：**不签名**。软件以作者自用为主，最多共享给周边人，不计划大规模推广，签名证书的成本（OV/EV 年费 + 维护）与收益不匹配。因此本方案以"提示可预期、用户可自助处理"为目标，不把签名列为交付项；代价是 SmartScreen、UAC 与 Office"未知发布者"提示会长期存在，安装说明需写清"更多信息 → 仍要运行"、SHA-256 校验与禁用后的修复步骤。若以后扩大分发范围、进入企业环境或出现明显因未签名导致的拦截，再重新评估：OV 证书需要积累信誉，EV 可立即获得 SmartScreen 信任，签名同时能消除"未知发布者"并显著缓解杀软误报。

## 6. Word 2013 / 2016 / 365 兼容边界

### 6.1 支持矩阵

| 环境 | 结论 | 依据/说明 |
| --- | --- | --- |
| Word 2013（15.0）x86/x64 | 目标支持 | 本项目 Word 实测环境即 15.0，MathML 剪贴板粘贴、DOCX 原生公式已通过；SVG 插入不支持（Word 2016+ 才有），导出 SVG 走桌面程序另存文件 |
| Word 2016/2019/2021/2024（16.0） | 目标支持，需实测 | 与我们用到的 API 面一致；未逐版本验证前只能标"待实测" |
| Microsoft 365（16.0，Current/Semi-Annual） | 目标支持，需随通道回归 | 通道更新可能影响粘贴行为与企业策略（受保护视图、加载项管控） |
| 32 位 Office on 64 位 Windows | 支持 | 加载项 AnyCPU，引擎独立 x64 进程 |
| 64 位 Office | 支持 | 同上 |
| 32 位 Windows | 不支持 | 引擎是 x64 包；安装器已限制 `ArchitecturesAllowed=x64compatible`（`installer/FormulaStudio.iss:11`） |
| Word ARM64 | 不支持 | VSTO/COM 加载项在 ARM64 Office 不可用 |
| Word for Web / UWP / Mac | 不支持 | 无法运行 COM/VSTO 加载项 |
| WPS | 不支持加载项 | 加载项不会加载；桌面程序功能不受影响 |
| 受保护视图 / IRM / 只读保护文档 | 不可插入 | 加载项检测 `Document.ProtectionType` 与只读状态，给出明确提示而不是抛 COM 异常 |
| .doc（Word 97-2003 兼容模式） | 可识别、可插入，但保存会降级 | 检测到非 `.docx` 时提示"另存为 .docx 以保留公式结构" |

补充边界：

- Word 2013 已于 2023 年 4 月结束支持，只做"能跑、主要路径可用"的尽力支持，不承诺长期回归。
- Word 2013 无 SVG 支持，`assets` 里的图标与插入内容都用 PNG。
- Word 2013 的"粘贴选项"对 MathML 的行为已在本项目验证（`app/clipboard.py:39` 的注释就是为该版本写的），新增的 RTF 兜底同样适用于 2013。

### 6.2 API 使用约束

- 只使用 Word 2010+ 稳定的接口：`Selection`、`Range.WordOpenXML`、`Selection.PasteAndFormat`、`Application.UndoRecord`、`CustomTaskPane`（Phase 2）；`Range.InsertXML` 本次不使用（§4.2）。
- 不使用 2016+ 新增或语义变化的接口（如 SVG 相关、协作/评论新 API），避免 2013 直接编译/运行报错。
- 不依赖 Word 界面语言：所有字符串资源放加载项资源文件，Ribbon 用 `getLabel` 动态取；Office 显示语言不影响功能。
- 加载项不注册 Word 事件钩子之外的全局状态；`DocumentBeforeClose` 只用来清理临时文件，不阻塞保存。

### 6.3 测试矩阵（实测范围必须写进交付报告）

| 维度 | 取值 |
| --- | --- |
| Windows | 10 22H2（现有实测机）、11 x64（目标，待实测） |
| Word | 2013 15.0 x86、2013 15.0 x64、2016 16.0 x64、M365 当前通道 x64（按可得性） |
| 关键用例 | 冷启动加载；截图识别插入；多行识别逐条插入；选区 LaTeX→公式；公式→LaTeX；草稿恢复；DOCX 导出；引擎崩溃重启；Word 崩溃后引擎退出；卸载后注册表清理；无 VSTO 运行时提示；32 位 Word 连接 64 位引擎 |
| 现有回归 | `python -m unittest discover -s tests`、`ruff check .`、`compileall`、`tools/verify_final_word.py` 全部保持通过（证明桌面版未被破坏） |

## 7. 对现有工程的改动清单

| 类型 | 文件 | 改动 |
| --- | --- | --- |
| 新增 | `app/service/engine.py`、`pipe.py`、`protocol.py`、`dispatch.py` | 服务入口、管道服务器、帧编解码、方法分发 |
| 新增 | `app/capture.py` | 从 `app/ui/main.py:37 Capture` 抽出（引擎不能 import 主窗口，否则会拉起 WebEngine） |
| 修改 | `app/ui/main.py` | 改为 import 抽出的 `Capture`；行为不变 |
| 修改 | `main.py` | 增加 `--engine`、`--pipe`、`--parent-pid`、`--latex-file` 参数分流 |
| 修改 | `FormulaStudio.spec` | `hiddenimports` 补 `win32pipe`、`win32file`、`win32security`、`ntsecuritycon`；加入 `app.service.*` |
| 新增 | `addin/`（C# VSTO 工程） | Ribbon、命令、选区/插入、PipeClient |
| 修改 | `installer/FormulaStudio.iss` | 加载项文件、注册表、VSTO 运行时、环境检查页、修复模式、卸载清理 |
| 新增 | `tools/verify_engine_pipe.py` | 无 Word 的协议回归（启动引擎、hello、转换、草稿、空闲退出） |
| 新增 | `tools/test_addin.py` | 用 Word COM 验证 `COMAddIns` 已连接、执行插入命令、检查 OMML 结构 |
| 修改 | `tests/` | 帧编解码、错误码、草稿槽位、设置白名单的单测 |
| 修改 | `docs/`、`SHA256SUMS.txt`、发布脚本 | 兼容性报告、说明书、版本基线、哈希清单同步 |

## 8. 工作量估算

假设：1 名熟悉现有 Python 工程的开发者 + 1 名熟悉 VSTO/Office 开发的工程师（可同一人分期做）；构建环境为 VS2022（Office/SharePoint 开发工作负载）、Inno Setup 6.7.4、现有 Python 3.12 环境；模型与转换逻辑零改动。

| 包 | 内容 | 人天 |
| --- | --- | --- |
| P0 | 协议定义、帧编解码、管道服务器骨架、错误码 | 5–6 |
| P1 | 引擎服务化：`--engine` 分流、隐藏 ServiceWindow、热键/截图复用、模型预热与空闲卸载、父进程看门、日志 | 7–9 |
| P2 | .NET PipeClient：连接/握手/超时/重连/取消/进度事件 | 4–5 |
| P3 | 截图识别链路：热键冲突提示、结果通知、逐条插入、无 Word 时剪贴板兜底 | 6–8 |
| P4 | 文档侧读写：MathML+RTF 粘贴与剪贴板保护、UndoRecord 合并、OMML→LaTeX、选区 LaTeX→公式、保护文档/兼容模式提示 | 8–10 |
| P5 | Ribbon（XML + 图标 + 状态 + 启用条件）与设置/诊断/修复对话框 | 5–6 |
| P6 | 草稿三槽位、settings 读写与并发、引擎状态 | 3–4 |
| P7 | 安装器：加载项打包、注册表（含 32/64 规则）、VSTO 运行时检测与离线安装、环境检查页、升级/卸载/静默安装 | 6–8 |
| P8 | 测试矩阵与实机验证（Windows×Word×位数、无签名信任流程、崩溃恢复、32 位 Word、性能/内存） | 8–11 |
| P9 | 文档与发布：部署说明、信任提示自助页、哈希、版本基线、说明书更新 | 3–4 |
| P10 | 联调缓冲与现场问题（杀软、策略、Office 差异） | 5–8 |
| 合计 | | **60–80** |

分期建议：

- **MVP（可交付试用）**：P0–P3 + P4 的"公式→LaTeX / LaTeX→公式" + P5 核心按钮 + P6 + P7 最小安装，约 **25–32 人天**。验收标准：一次安装后 Word 出现"公式"选项卡，截图识别可插入，选区互转可用，卸载干净。
- **完整版**：补齐多行逐条插入、剪贴板保护、32 位 Word、VSTO 缺失路径、测试矩阵与文档，约 **60–80 人天**。
- **可选增强**：任务窗格 WebView2 编辑（+12–18 人天）、多槽位草稿（+3–4 人天）。`Range.InsertXML` 直插本次不做（已定稿，见 §4.2）；若以后出现成批插入需求再单独立项（+3–5 人天）。

## 9. 风险与决策点

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 部分 Office 部署缺 VSTO 运行时；企业策略禁用未签名加载项 | 加载项不加载 | 运行时缺失：安装前检测 + 随包离线安装；策略禁用未签名加载项：已定稿不签名，按不支持处理并在文档中说明（§5.5、§9） |
| Word 2013 与 365 粘贴行为差异 | 插入失败或公式变文本 | 主路径固定 MathML+RTF、不给 HTML；先做 2013 与 365 两端实测，再补中间版本 |
| 3.4 GB 安装体量与下载体验 | 安装耗时长、SmartScreen 概率高 | 保持单包；可另出"仅 CPU 模型"精简包（体积约减半）作为选项，不改变架构 |
| 全局热键与桌面程序互斥 | 用户困惑 | 一次性提示 + 一键打开设置；关掉"Word 全局热键"后不再常驻 |
| 引擎冷启动慢（CPU 首次约 8 s） | 首次体验差 | 预热 + 进度通知 + 状态栏提示；CUDA 环境约 1 s |
| 加载项异常导致 Word 崩溃并被禁用 | 用户无法使用 | 全链路 try/catch、日志、自动退化剪贴板、Ribbon"修复加载项" |
| 与桌面程序同时写 `settings.json` | 设置丢失 | 原子写 + mtime 比对重读；冲突时以最后保存为准并在状态里提示 |
| VSTO 方案被判定不可行（政策/运行时无法保证） | 需要换实现 | 备选：原生 COM `IDTExtensibility2` + 自注册（免 VSTO），代价是需 x86/x64 双构建、约 +10–15 人天；架构上管道协议与 Ribbon 逻辑可原样复用 |

决策记录：

| 事项 | 状态 | 结论 |
| --- | --- | --- |
| 发布签名 | **已定稿：不签名** | 软件以作者自用为主，最多共享给周边人，不计划大规模推广；签名证书的年费与维护成本在这类使用场景下与收益不匹配，因此安装器、`FormulaStudio.exe`、加载项 DLL 与 `.vsto` 一律不签名。影响：SmartScreen、UAC（仅装 VSTO 运行时那一步）与 Office"未知发布者"提示会长期存在，靠安装说明、SHA-256 清单和"修复加载项"入口自助处理（§5.5）；企业"仅加载已签名加载项"策略下不可用，按不支持处理。若以后扩大分发范围、进入企业环境或未签名拦截成为主要反馈，再按 §5.5 末段重新评估（OV 需积累信誉，EV 可即时获得信任）。 |
| 全局热键归属 | **已定稿：方案 A（引擎独占）** | 复用 `app/hotkey.py`、现有截图浮层与"截图后自动识别"流程，不在加载项里重复实现屏幕捕获。依据：个人自用、小范围共享，优先已验证且维护成本低的路径；"桌面程序与引擎只能有一个占用组合键"的限制可接受，冲突用一次性提示 + 设置入口处理（§3.5）。 |
| 插入通道 | **已定稿：MathML + RTF 剪贴板** | 该组合已在 Word 15.0 实测通过（10 个剪贴板用例，且不给 HTML）；`Range.InsertXML` 不做，只记录为以后的可选项。依据同上：优先已验证、维护成本低的路径，不为尚未出现的批量插入需求预付验证成本（§4.2）。 |
| VSTO 清单签名 | **补充事实 + 已授权例外：清单签名不可避免** | “不签名”指不做 Authenticode 代码签名（安装器、`FormulaStudio.exe`、加载项 DLL 均不签名，该结论不变）。但 VSTO 的 MSBuild 目标在生成 `.dll.manifest` / `.vsto` 前强制校验 ClickOnce 清单签名（`errCertificateMissingForManifestSigning`，随后 `ManageCertificateStore` 还要求证书指纹），没有证书就无法产出可注册的 VSTO 产物。经用户明确授权，构建时创建并使用一次性自签名清单证书 `CN=Formula Studio Add-in Build`（指纹 `D84D3ABD0B044DC3B56E5A16496B897A1D69A131`，5 年有效，仅存当前用户证书存储，不导出、不随安装包分发，由 `addin/build.ps1 -CreateCertificate` 维护）。该证书仅用于清单完整性校验，不影响 SmartScreen、UAC 与 Office“未知发布者”提示，§5.5 的信任提示处理不变。若以后要求“连清单也不签名”，只能改走备选的 IDTExtensibility2 自注册方案（下行备选）。 |

## 10. 验收标准

1. 全新 Windows 10 2004+ x64 机器上，运行一个 Setup 完成安装；Word 启动后出现"公式"选项卡；不要求用户安装 Python。
2. Word 2013 x86、Word 2016 x64、M365 x64 各完成 10 项关键用例（§6.3），插入后的公式在 Word 内可继续编辑（非图片、非文本）。
3. 连续 100 次"截图识别→插入"无 Word 崩溃；手动结束引擎进程后，下一次操作能自动恢复且不丢当前文档内容。
4. 关闭 Word 后 10 s 内引擎进程退出；Word 崩溃后同样在 10 s 内退出（看门线程生效）。
5. 卸载后注册表 `Word\Addins\FormulaStudio.WordAddin` 与加载项文件被清除，`%LOCALAPPDATA%\FormulaStudio` 保留。
6. 现有桌面版回归全部通过（unittest / ruff / compileall / `tools/verify_final_word.py`），`FormulaStudio.spec` 构建产物与 V2.5.5 行为一致。
7. 兼容性报告与说明书明确列出"已实测/待实测"的 Word 版本与位数，不把目标兼容写成已验证。

## 11. 实施进度（2026-12-15）

已完成并验证的引擎侧 MVP：

| 任务 | 落点 | 状态 |
| --- | --- | --- |
| 截图浮层抽出，桌面端复用 | `app/capture.py`、`app/ui/main.py` | 完成，现有 132 项回归通过 |
| 协议层 | `app/service/protocol.py` | 完成，含帧编解码/错误码单测 |
| 命名管道（重叠 I/O、多连接、广播、连接上限） | `app/service/pipe.py` | 完成，含真实管道往返/广播/超时单测 |
| 方法分发 | `app/service/dispatch.py` | 完成，覆盖 hello/ping/ocr/convert/export/draft/settings/diagnostics/shutdown |
| 引擎入口、单实例、父进程看门、热身/空闲回收 | `app/service/engine.py`、`main.py --engine` | 完成 |
| OCR 会话预加载与释放 | `app/ocr/service.py`（`prepare`/`unload`、加载锁与 torchvision 预检） | 完成，原有识别路径不变 |
| 端到端验证 | `tools/verify_engine_pipe.py` | 通过：启动约 1.1 s、双公式 MathML/OMML、草稿、OCR（CPU 识别出 `\mathbf{x}=\mathbf{2}`）、正常退出；CPU 与 CUDA 识别均实测通过 |
| 打包配置 | `FormulaStudio.spec`、`requirements.txt` | 完成：补 pywin32/服务模块 hiddenimports |

加载项侧（同日推进）：

| 任务 | 落点 | 状态 |
| --- | --- | --- |
| VSTO 工程骨架（AnyCPU、net472、XML Ribbon、Embed Interop Types） | `addin/FormulaStudio.WordAddin/FormulaStudio.WordAddin.csproj`、`ThisAddIn.cs`、`ThisAddIn.Designer.cs`、`ThisAddIn.Designer.xml` | 完成，MSBuild 编译通过（0 警告） |
| 协议帧编解码与管道客户端（连接/握手/超时/重连/重启/通知） | `addin/.../Engine/Protocol.cs`、`EngineSession.cs` | 完成，与 `app/service/protocol.py` 逐字段对齐 |
| Word 侧插入与互转（MathML+RTF 剪贴板、UndoRecord 合并、剪贴板快照恢复、OMML→LaTeX） | `addin/.../Word/WordIntegration.cs`、`ClipboardGuard.cs` | 完成 |
| Ribbon 五组入口、引擎状态/诊断/修复/关于 | `addin/.../Ribbon/*`、`Commands/AddinController.cs`、`Ui/StatusForm.cs` | 完成 |
| 构建脚本 | `addin/build.ps1` | 完成（默认只编译；`-CreateCertificate` 产出完整 VSTO 三元组，见下方清单签名说明） |
| 安装器最小改造 | `installer/FormulaStudio.iss` | 完成：`{app}\Addin` 文件、HKCU 注册键、Manifest 转 `file:///…\|vstolocal`、Word/VSTO/.NET 环境检查 |

本机环境核实（2026-12-15 实测更正）：VS2022 Community 存在但 **Office/SharePoint 开发工作负载未安装**——`Microsoft.VisualStudio.Tools.Office.targets` 缺失，`addin/build.ps1` 构建失败（MSB4226）。VSTO 运行时仅检测到 32 位 `v4`（10.0.40820），64 位 `v4R` 注册键缺失（`C:\Program Files\Common Files\microsoft shared\VSTO\10.0\VSTOLoader.dll` 存在）。.NET Framework 4.7.2/4.8 目标包、Office 2013 PIA（GAC 15.0.0.0）就绪。**本机已安装 Microsoft Office 2013**（Word 15.0.4569.1504，64 位，`C:\Program Files\Microsoft Office\Office15`，含 `MML2OMML.XSL`）；同时安装并运行了 **WPS Office 12.1.0.26885**，它劫持了 `Word.Application` ProgID（LocalServer32 → `wps.exe`），`app/word_com.py` 的安全检查会因此拒绝 Word 自动化。实测：`tools/verify_final_word.py` 通过（10 剪贴板 + 5 DOCX 原生公式）；`test_addin.py` 因 WPS 劫持被拒。要跑通加载项验证，需先关闭 WPS，并补装 VS Office 工作负载与 64 位 VSTO 运行时。

清单签名（已解决）：VSTO 的 MSBuild 目标强制要求 ClickOnce 清单签名——未启用时在生成 `.dll.manifest` / `.vsto` 之前就报 `Cannot build because the ClickOnce manifest signing option is not selected`（任务 `VerifyClickOnceSigningSettings`），启用后又要求证书指纹（任务 `ManageCertificateStore`）。即“完全不签名”无法产出可注册的 VSTO 产物。经用户明确授权，已创建一次性自签名清单证书 `CN=Formula Studio Add-in Build`（指纹 `D84D3ABD0B044DC3B56E5A16496B897A1D69A131`，5 年有效，仅存当前用户证书存储，不导出、不随安装包分发），并用它完成构建。该证书只做清单完整性校验，不是 Authenticode 签名，不改变 SmartScreen 与“未知发布者”表现，因此不改变 §9 的“不签名”结论（见 §9 决策记录）。

`.vsto` 产物与自检结果（`addin\FormulaStudio.WordAddin\bin\Release`）：

| 产物 | 大小 | 自检 |
| --- | --- | --- |
| `FormulaStudio.WordAddin.dll` | 68 096 B | 程序集版本 2.5.5.0，中文字面量完好，内嵌资源 `FormulaStudio.WordAddin.Ribbon.FormulaStudioRibbon.xml` 名称与代码常量一致 |
| `FormulaStudio.WordAddin.dll.manifest` | 15 840 B | 含 `vstov4:customization` → `appAddIn application="Word" loadBehavior="3" keyName="FormulaStudio.WordAddin"`，friendlyName 为“Formula Studio 公式工具” |
| `FormulaStudio.WordAddin.vsto` | 6 755 B | 含 `publisherIdentity`（CN=Formula Studio Add-in Build）与 `dsig:Signature`，可被 `Manifest` 注册键以 `file:///…\|vstolocal` 引用 |
| `Microsoft.Office.Tools.Common/Word.v4.0.Utilities.dll` | 32 664 / 172 432 B | 随 DLL 一同部署（与 VSTO 模板的 Copy Local 一致） |

下一步：在本机（Word 2013 x64）跑 §6.3 的 10 项关键用例（重点：XML Ribbon 的 `CreateRibbonExtensibilityObject` 覆写在 Word 2013 上的加载、MathML+RTF 粘贴）；32 位 Word 连 64 位引擎、2016/M365 仍需另机验证。注意 `.vsto` 的清单签名证书是“每台构建机一份”：在新机器上重新构建时执行 `addin\build.ps1 -CreateCertificate` 会自动复用或新建同名证书，产物本身不含私钥。

本机 OCR 依赖补充：安装 `torch 2.7.1+cpu` / `torchvision 0.22.1+cpu`（仅 transformers 视觉处理器需要，识别推理仍由 onnxruntime 完成；cu128 torch 轮子 3.2 GB，与本地下载带宽不匹配），已写入 `requirements-ocr.txt`。`app/ocr/service.py` 增加加载锁与 torchvision 预检，避免预热线程与管道线程同时首次导入 transformers 时出现 "cannot import name 'TrOCRProcessor'"。

## 12. 关键文件索引

| 关注点 | 文件 |
| --- | --- |
| 版本号 | `app/__init__.py`（`2.5.5`） |
| 产品简介 | `软件功能简介.md`、`README.md` |
| 引擎服务 | `app/service/engine.py`、`app/service/dispatch.py`、`app/service/pipe.py` |
| 线协议 | `app/service/protocol.py` |
| 截图浮层 | `app/capture.py` |
| 剪贴板 / RTF / DOCX | `app/clipboard.py`、`app/math_rtf.py`、`app/word_export.py` |
| 转换与字号字体 | `app/converters/core.py`、`app/converters/math_size.py`、`app/math_fonts.py` |
| 识别 | `app/ocr/service.py`、`app/ocr/results.py` |
| Word 加载项 | `addin/FormulaStudio.WordAddin/`（ThisAddIn.cs、Engine/、Commands/、Word/、Ribbon/、Ui/） |
| Ribbon 按钮 | `addin/FormulaStudio.WordAddin/Ribbon/FormulaStudioRibbon.xml` |
| 安装器 | `installer/FormulaStudio.iss` |
| 构建脚本 | `addin/build.ps1` |
| 验证工具 | `tools/verify_engine_pipe.py`、`tools/test_addin.py`、`tools/verify_final_word.py` |
| 兼容性报告 | `docs/独立软件兼容性与交付报告.md` |
| 版本基线 | `docs/版本与验证基线.json` |

---

## 13. 修订记录（2026-12-16）

本轮开发/修订把原「五组」蓝图收敛为「两组」，并完成编辑器集成与若干缺陷修复。要点：

| # | 修订项 | 落点与说明 |
| --- | --- | --- |
| 1 | 选项卡位置 | `Ribbon/FormulaStudioRibbon.xml` 的 `insertAfterMso` 由 `TabHome` 改为 `TabView`，公式选项卡紧跟「视图」之后 |
| 2 | Ribbon 收敛两组 | 删除识别（截图/粘贴图片/打开图片/插入上次）、草稿、编辑三组，及「插入剪贴板公式」「导出 DOCX」；最终「插入」（插入公式、选区 LaTeX 转公式、公式转 LaTeX）+「工具」（引擎状态、打开设置、环境诊断、修复加载项、关于） |
| 3 | 插入公式＝打开桌面编辑器 | `Commands/AddinController.cs` 的 `InsertFormula()` 改用 `EngineSession.LocateDesktopApp()` 定位 exe，以 `--insert-mode --result <临时文件>` 启动；`RunEditorInsertLoop()` 轮询结果文件（150ms）支持多次即时插入与关闭后落盘插入，按内容去重避免重复 |
| 4 | 定位桌面版 exe 修复 | `.NET` 影子复制导致 `Assembly.Location` 落在 `%LOCALAPPDATA%\assembly\dl3`，改为从注册表 `HKCU\...\Word\Addins\FormulaStudio.WordAddin` 的 `Manifest` 反查真实目录再逐级查找；新增 `LocateDesktopApp()`（不理会 `FORMULA_STUDIO_ENGINE` 覆盖） |
| 5 | 桌面编辑器插入模式 | `main.py` 新增 `--insert-mode`/`--result` 参数；`app/ui/main.py` 插入模式跳过 OCR/设置页（少建一个 WebEngine 渲染进程，加快启动）、隐藏「截图识别/系统设置」标签；`editor_page` 新增「插入到 Word」按钮（`insert_to_word()` 写回结果文件） |
| 6 | 关闭插入确认 | `closeEvent` 插入模式新增 `_confirm_close_insert()`：有公式时弹「关闭后会把当前公式插入到 Word 光标处」确认框，带「下次不再提示」复选框，持久化到 `settings.json` 的 `insert_close_confirm`（`app/settings.py`） |
| 7 | 符号面板交互 | `app/ui/symbol_panel.py` 的 `HoverMenuButton` 删除悬停定时器与全局 `eventFilter`，模板按钮改为仅点击打开菜单（保留 `InstantPopup`） |
| 8 | 桌面版 OCR 报错修复 | `app/ocr/service.py` 移除硬性 `import torchvision`（transformers 4.53.3 已用 PIL/numpy 预处理 + onnxruntime 推理，无需 torch/torchvision），`app/service/engine.py` 的软检查一并移除；实测 `prepare`+`recognize` 无 torch 可跑通 |
| 9 | 系统设置注册加载项 | `app/ui/settings_center.py` 新增「注册 Word 加载项」按钮；`main.py` 的 `register_word_addin()` 写 HKCU 注册表（FriendlyName/Description/LoadBehavior=3/Manifest），`_locate_addin_vsto()` 自动查找 `{app}\Addin` 或开发版 `addin\...\bin\Release` |
| 10 | 模型注入提醒 | PyInstaller `--clean` 会清空 `dist\FormulaStudio`，须重建后重跑 `tools/stage_standalone.py` 重新注入模型/说明书/许可，否则报「pix2text 本地模型未部署」 |
| 11 | 符号/模板菜单（已撤销） | 曾用 `tools/gen_ribbon_symbols.py` 把全部符号分类（401 按钮）整合进 Ribbon；因生成器控件 id 重复（82 个）导致 Word 静默丢弃整个选项卡，修复唯一 id 后按用户要求**回复简洁两组**；脚本与 `InsertSymbol`/`OnInsertSymbol` 保留备用 |

验证：`tools/test_addin.py` 14/14 通过（加载项连接、引擎惰性启动 hello、MathML+RTF 剪贴板插入 oMath、选区 LaTeX↔公式、多行逐条插入、导出 DOCX、环境诊断、引擎重启、空闲退出）。
