# 首批可靠性改进任务清单

2026-12-17 · Phase 4 源码已实施，全量回归 155/156 通过，部分实机验收待完成 · [已确认的实施方案](plan.md) · [M01](../spec/SPEC-runtime-config.md) · [M02](../spec/SPEC-data-storage.md) · [M05](../spec/SPEC-document-state.md)

[逐项验证记录](verification.md) · 实施、验证与阶段评审分别勾选。未勾选项含尚未完整实测的情况。

## 执行与记录

按编号串行集成。每组三项通过检查点后进入下一组。先记录现有工作树差异，再补充失败用例或确认现有行为已达标，随后实现最小改动并复测。不得覆盖原有修改。文件清单为预计范围，带「新增」的文件在对应任务中创建。S 为 1–2 个文件，M 为 3–5 个文件。STO-04 同时覆盖桌面与引擎，须两项均通过。

在已装工程依赖的独立 PowerShell 会话中，从 FormulaStudio 根目录执行。每个检查点执行编译及本组全部验证命令，最终再全量回归。只记录真实结果，缺依赖、跳过与通过分开。记录任务号、规格号、版本、环境、结果、证据路径和未测项。若发生数据丢失，按方案回退本轮差异并保留现场。

```powershell
$env:FORMULA_STUDIO_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
python -c "import PySide6, PySide6.QtWebEngineWidgets, PIL, lxml"
python -m compileall -q app tests
```

## A · 环境与校验

### T01 环境路径与模型回退

- [x] 源码实施或现有行为核对完成。

依赖 无 · M · CFG-01、CFG-06

核对源码、冻结、隔离目录优先级。只在现有行为与规格不符时改路径逻辑。

涉及 `app/runtime.py`、`app/ui/main.py`、`tests/test_standalone.py`

- [ ] 验收通过。三种运行方式均写到预期目录。模型路径失效时默认模型可用则提示回退，否则列出检查路径且仍能编辑。
- [ ] 验证并留证。用临时模型目录覆盖存在与缺失两种情形，补做隔离安装版实测。

```powershell
python -m unittest discover -s tests -p "test_standalone.py" -v
```

### T02 统一缩放与整批校验

- [x] 源码实施或现有行为核对完成。

依赖 T01 · M · CFG-03

提取公共字段校验，保留各入口白名单。区分启动容错与主动提交。

涉及 `app/settings.py`、`app/service/dispatch.py`、`app/ui/main.py`、`tests/test_standalone.py`、`tests/test_engine_dispatch.py`

- [x] 验收通过。仅接受 75 到 400 的整数。布尔、字符串和越界值均拒绝，混合提交不改变其他字段。
- [ ] 验证并留证。分别提交 74、75、400、401、True 和字符串，比较内存及磁盘。

```powershell
python -m unittest discover -s tests -p "test_standalone.py" -v
python -m unittest discover -s tests -p "test_engine_dispatch.py" -v
```

### T03 统一 Office 目录含义

- [x] 源码实施或现有行为核对完成。

依赖 T02 · M · CFG-02

两端共用 Office 目录检查，空字符串恢复自动发现。

涉及 `app/settings.py`、`app/service/dispatch.py`、`app/ui/main.py`、`tests/test_engine_dispatch.py`、`tests/test_standalone.py`

- [x] 验收通过。有效目录通过，缺少 MML2OMML.XSL 时整批拒绝，清空后重启仍为空值。
- [x] 验证并留证。用临时目录验证路径规则，文件存在性测试不计为 Office 转换实测。

```powershell
python -m unittest discover -s tests -p "test_engine_dispatch.py" -v
python -m unittest discover -s tests -p "test_standalone.py" -v
```

### 检查点 A

- [ ] 编译及本组回归通过，复核 T01 至 T03 的证据并完成阶段评审。
- [ ] 安装版路径与模型回退实测，桌面和引擎对同一字段得出相同结论。

## B · 配置提交

### T04 损坏配置的安全替换

- [x] 源码实施或现有行为核对完成。

依赖 T03 · M · CFG-07

引入同目录临时写入和替换，配置损坏时优先备份原始字节。

涉及 `app/file_io.py`（新增）、`app/settings.py`、`tests/test_services.py`

- [x] 验收通过。备份失败不替换，错误可见。成功时备份字节一致，已有备份不受影响。
- [ ] 验证并留证。注入备份与替换失败，检查原件及临时文件。

```powershell
python -m unittest discover -s tests -p "test_services.py" -v
```

### T05 双实例配置合并

- [x] 源码实施或现有行为核对完成。

依赖 T04 · M · CFG-05

增加本机路径锁、原始字节摘要和字段三方比较。自动修复与关闭偏好仅提交本次变化。

涉及 `app/file_io.py`、`app/settings.py`、`app/ui/main.py`、`app/service/dispatch.py`、`tests/test_settings_concurrency.py`（新增）

- [x] 验收通过。两实例不同字段均保留，同字段冲突保留磁盘值与待提交值。快捷键与强制占用成组处理。
- [ ] 验证并留证。用独立进程同步起跑，覆盖锁超时、同值、冲突和失效模型路径自修复。

```powershell
python -m unittest discover -s tests -p "test_settings_concurrency.py" -v
```

### T06 快捷键提交失败恢复

- [x] 源码实施或现有行为核对完成。

依赖 T05 · M · CFG-04

在窗口线程记录原注册模式，准备写入后切换注册。失败时释放新资源，恢复并核验旧状态。

涉及 `app/settings.py`、`app/ui/main.py`、`app/service/dispatch.py`、`app/service/engine.py`、`tests/test_hotkey.py`

- [ ] 验收通过。直接注册、引擎转发、强制占用、未启用均可恢复。旧键已被抢占时显示真实失败状态。
- [ ] 验证并留证。分别注入注册、替换及恢复失败。Windows 隔离会话验证转发、计时器和重复触发。

```powershell
python -m unittest discover -s tests -p "test_hotkey.py" -v
```

### 检查点 B

- [ ] 编译及本组回归通过，复核 T04 至 T06 的证据并完成阶段评审。
- [ ] 两实例并发修改和 Windows 热键恢复实测，无残留占用。

## C · 文件保护

### T07 保护损坏和不可读草稿

- [x] 源码实施或现有行为核对完成。

依赖 T06 · M · STO-07

将带状态的草稿读取接入启动及关闭，区分缺失、空白、无权限和编码损坏。

涉及 `app/drafts.py`、`app/ui/main.py`、`tests/test_final_safety.py`

- [x] 验收通过。损坏文件可备份时逐字节保留。读取或备份失败时禁止自动覆盖并显示路径。
- [ ] 验证并留证。模拟权限异常、非法编码和备份失败，再执行正常退出。

```powershell
python -m unittest discover -s tests -p "test_final_safety.py" -v
```

### T08 安全另存与文本导出

- [x] 源码实施或现有行为核对完成。

依赖 T07 · M · STO-05

让草稿、LaTeX 另存和识别文本导出共用条件替换。覆盖确认后重新核对磁盘版本。

涉及 `app/file_io.py`、`app/drafts.py`、`app/ui/main.py`、`tests/test_final_safety.py`、`tests/test_editor_word_actions.py`

- [ ] 验收通过。写入或替换失败时原件、已保存路径不变，不显示成功。草稿失败保留窗口。
- [ ] 验证并留证。对三种入口分别注入写入及替换异常，比较原始字节。覆盖确认期间另写文件再重试。

```powershell
python -m unittest discover -s tests -p "test_final_safety.py" -v
python -m unittest discover -s tests -p "test_editor_word_actions.py" -v
```

### T09 新建与打开前保护原稿

- [x] 源码实施或现有行为核对完成。

依赖 T08 · M · STO-08

打开时先读取目标，再保护原稿。新建和打开仅在保护成功后切换文档。

涉及 `app/drafts.py`、`app/ui/main.py`、`tests/test_final_safety.py`

- [ ] 验收通过。非空原稿进入 previous-draft.tex。读取或备份失败保留原文本和路径。
- [ ] 验证并留证。核对正常新建、打开、不可读目标、上一份备份被占用。

```powershell
python -m unittest discover -s tests -p "test_final_safety.py" -v
```

### 检查点 C

- [ ] 编译及本组回归通过，复核 T07 至 T09 的证据并完成阶段评审。
- [ ] 保存异常后仍可编辑，原文件字节和文档路径保持不变。

## D · 多实例退出

### T10 按槽位提交退出草稿

- [x] 源码实施或现有行为核对完成。

依赖 T09 · M · STO-01、STO-02、STO-03、STO-06

编辑与识别槽位分别记录加载、主动修改和成功写入状态。禁用恢复时旧稿首次替换须确认。

涉及 `app/drafts.py`、`app/ui/main.py`、`tests/test_final_safety.py`

- [ ] 验收通过。中文多行独立恢复。未修改不写，主动清空可保存，取消覆盖保留窗口。第二槽失败重试不重复提交第一槽。
- [ ] 验证并留证。用两份旧稿切换恢复开关，追踪写入次数并注入第二槽失败。

```powershell
python -m unittest discover -s tests -p "test_final_safety.py" -v
```

### T11 桌面双进程冲突保护

- [x] 源码实施或现有行为核对完成。

依赖 T10 · M · STO-04

锁内比较预期版本和最新状态，再替换。冲突后解锁，允许另存或取消。

涉及 `app/file_io.py`、`app/drafts.py`、`app/ui/main.py`、`tests/test_draft_conflicts.py`（新增）

- [ ] 验收通过。两个进程从同一状态写不同值时只有一个成功。另一方保留本地稿，另存失败不退出。
- [ ] 验证并留证。分别从已存在和缺失目标起跑，验证相同内容幂等、未修改窗口退出、锁超时。

```powershell
python -m unittest discover -s tests -p "test_draft_conflicts.py" -v
```

### T12 引擎草稿与桌面互操作

- [x] 源码实施或现有行为核对完成。

依赖 T11 · M · STO-04

将连接传给草稿处理器，按连接和槽位维护基线。截图开始记录版本，识别完成先取回基线再重置会话。

涉及 `app/service/dispatch.py`、`app/service/engine.py`、`app/service/pipe.py`、`tests/test_engine_dispatch.py`、`tests/test_engine_pipe.py`

- [ ] 验收通过。无基线仅允许新建或同值写入。过期写入及清空返回 DRAFT_FAILED。重连无旧授权。截图冲突仍交付识别结果并提示未保存。
- [ ] 验证并留证。双客户端读取后交错保存和清空，再断线重连。模拟截图期间桌面改稿，核查最新内容和返回通知。

```powershell
python -m unittest discover -s tests -p "test_engine_dispatch.py" -v
python -m unittest discover -s tests -p "test_engine_pipe.py" -v
```

### 检查点 D

- [ ] 编译及本组回归通过，复核 T10 至 T12 的证据并完成阶段评审。
- [ ] 普通窗口与引擎交错写入无静默覆盖，逐槽重试成功。

## E · 编辑与保存

### T13 文档身份与保存回执

- [x] 源码实施或现有行为核对完成。

依赖 T12 · M · DOC-07

为新建和成功打开分配新身份。保存记录提交快照，草稿与用户文件分别记账。

涉及 `app/document_state.py`（新增）、`app/ui/main.py`、`tests/test_document_state.py`（新增）、`tests/test_final_safety.py`

- [ ] 验收通过。保存 A 后已输入 B 则 B 仍未保存。失败不改原路径和快照。旧文档回执不影响新文档。
- [ ] 验证并留证。手动控制回执顺序，覆盖保存失败、另存失败、同内容跨文档和草稿保存。

```powershell
python -m unittest discover -s tests -p "test_document_state.py" -v
python -m unittest discover -s tests -p "test_final_safety.py" -v
```

### T14 拒绝空结果并保留未完成源码

- [x] 源码实施或现有行为核对完成。

依赖 T13 · M · DOC-01、DOC-02、DOC-06

送入前判断空白，非空未完成公式原样进入源码。沿用渲染修订过滤旧回调，程序回显不重复记账。

涉及 `app/document_state.py`、`app/ui/main.py`、`app/ui/visual_editor.py`、`tests/test_editor_word_actions.py`、`tests/test_visual_editor.py`

- [ ] 验收通过。空结果不改页签、文本、路径、历史或修订。未完成分式不以旧预览输出，修正后双向同步恢复。
- [ ] 验证并留证。输入空串、空行和未完成分式，延迟送回旧预览，核对修正后的修订次数。

```powershell
python -m unittest discover -s tests -p "test_editor_word_actions.py" -v
python -m unittest discover -s tests -p "test_visual_editor.py" -v
```

### T15 整篇替换确认及撤销

- [x] 源码实施或现有行为核对完成。

依赖 T14 · M · DOC-03

不同内容替换非空文档前确认，记录整篇替换边界。更新原连续送入测试，保留原断言。

涉及 `app/document_state.py`、`app/ui/main.py`、`app/ui/visual_editor.py`、`tests/test_editor_word_actions.py`、`tests/test_visual_editor.py`

- [x] 验收通过。相同内容不新增历史。取消不改状态。确认保留文件关联，一次撤销恢复原稿，重做恢复新稿。
- [ ] 验证并留证。在真实 WebEngine 中分别由源码和可视化入口撤销，验证后续输入优先撤销、新编辑清除重做。

```powershell
python -m unittest discover -s tests -p "test_editor_word_actions.py" -v
python -m unittest discover -s tests -p "test_visual_editor.py" -v
```

### 检查点 E

- [ ] 编译及本组回归通过，复核 T13 至 T15 的证据并完成阶段评审。
- [ ] 真实 WebEngine 完成送入、替换、撤销、重新编辑和保存。

## F · 异步与隔离

### T16 识别期间保护人工校正

- [x] 源码实施或现有行为核对完成。

依赖 T15 · M · DOC-04

冻结任务、图片、文档和起始修订。识别期间有手改时提供候选预览、采用或丢弃。

涉及 `app/document_state.py`、`app/ui/main.py`、`app/ui/ocr_preview.py`、`tests/test_ocr_preview.py`

- [ ] 验收通过。默认保留人工稿，不影响主编辑页。确认期间再次修改须重新核对修订。
- [ ] 验证并留证。控制识别返回时间，分别从源码和可视化修改，核对采用、丢弃与二次修改。

```powershell
python -m unittest discover -s tests -p "test_ocr_preview.py" -v
```

### T17 丢弃过期任务和复制快照

- [x] 源码实施或现有行为核对完成。

依赖 T16 · M · DOC-05

先检查会话、文档、图片和任务身份，再判断内容修订。复制回调同样检查所属文档。

涉及 `app/document_state.py`、`app/ui/main.py`、`app/ui/visual_editor.py`、`tests/test_ocr_preview.py`、`tests/test_editor_word_actions.py`

- [ ] 验收通过。过期结果不改新稿、页签或剪贴板。相同文本但身份不同也拒绝回写。
- [ ] 验证并留证。逆序触发两次回调、会话关闭后返回、换图或新建后返回，检查剪贴板哨兵。

```powershell
python -m unittest discover -s tests -p "test_ocr_preview.py" -v
python -m unittest discover -s tests -p "test_editor_word_actions.py" -v
```

### T18 隔离 Word 插入会话

- [x] 源码实施或现有行为核对完成。

依赖 T17 · M · DOC-08

插入模式独立创建文档状态，防止新建、打开及退出触碰普通用户草稿。

涉及 `app/document_state.py`、`app/ui/main.py`、`tests/test_final_safety.py`

- [x] 验收通过。普通窗口未保存内容和两份草稿不变，上一份备份不受插入窗口影响。回传通道保持兼容。
- [x] 验证并留证。两个窗口共享隔离目录，模拟插入回传，核对关闭前后草稿字节。真实 Word 插入确认归 M11。

```powershell
python -m unittest discover -s tests -p "test_final_safety.py" -v
```

### 检查点 F

- [ ] 编译及本组回归通过，复核 T16 至 T18 的证据并完成阶段评审。
- [ ] 核对全部 23 项验收证据，执行下方全量命令。单列安装、热键、WebEngine 和 Word 实测边界。

```powershell
python -m unittest discover -s tests -v
python -m ruff check app tests
```
