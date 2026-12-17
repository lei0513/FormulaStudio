# 首批可靠性改进验证记录

2026-12-17 · Formula Studio V2.5.6 源码工作树 · 对应 [任务清单](todo.md) 和 [实施方案](plan.md)

## 范围

在项目新建的 .venv 中使用 Python 3.12、requirements.txt、Ruff 和 CPU 版 onnxruntime 1.23.2。Windows 离屏 Qt，隔离 FORMULA_STUDIO_DATA_DIR。既有工作树含未提交修改，未重置、未提交、未安装或替换发布版。测试目录中的模型路径检查不等于 OCR 准确率测试。此环境没有部署完整 GPU 推理依赖。

编译和 Ruff 检查通过。全量与定向测试的统计以 unittest 最后输出为准。部分测试有意触发错误日志。原始日志保存在本机 logs 下，该目录被 Git 忽略。

## 需求追踪

| 任务 | 规格 | 证据与限制 |
|---|---|---|
| T01 | CFG-01、CFG-06 | test_standalone 覆盖冻结路径、模型失效回退和缺失提示。未实测重新打包的安装版 |
| T02、T03 | CFG-02、CFG-03 | test_engine_dispatch.test_office_reset_and_zoom 及 test_standalone。引擎边界值、无效混合提交、空目录和缺失文件已测。桌面复用校验 |
| T04、T05 | CFG-05、CFG-07 | test_settings_concurrency 模拟备份失败，两个独立进程从同一状态更新不同字段或同一字段。修复前发生缩放 150 被还原为 200 |
| T06 | CFG-04 | test_engine_dispatch.test_registration_rollback、test_hotkey。替换失败后恢复原组合键。外部程序抢占旧键、系统真实转发和强制占用回退未完整实测 |
| T07、T08 | STO-05、STO-07 | test_draft_conflicts、test_final_safety 验证备份失败、替换异常、失败保窗和原件字节。未逐个文件对话框注入磁盘故障 |
| T09、T10 | STO-01、STO-02、STO-03、STO-06、STO-08 | test_final_safety、test_document_state.test_second_slot_retry、test_draft_conflicts.test_disabled_restore。已测新建保护、拒绝未授权覆盖、清空和第二槽重试。未覆盖所有交互选择 |
| T11、T12 | STO-04 | test_draft_conflicts 双进程竞争已有或缺失文件，test_engine_dispatch 模拟独立连接和截图竞争，test_engine_pipe 验证管道。未用真实 Word 客户端复现并发 |
| T13、T14 | DOC-01、DOC-02、DOC-06、DOC-07 | test_document_state、test_editor_word_actions、test_visual_editor 测试保存回执、空白拒绝、保留未完成源码和预览同步 |
| T15 | DOC-03 | test_document_state 测试取消、确认、菜单、Ctrl+Z、Ctrl+Y 和真实 MathLive 快照 |
| T16、T17 | DOC-04、DOC-05 | test_document_state 模拟手改及迟到结果、旧复制快照，test_visual_editor 验证可视化输入后立即复制。未使用真实模型进行并发压力测试 |
| T18 | DOC-08 | test_insert_is_independent 检查插入会话新建、回传和关闭后普通窗口及草稿保持不变。Word 内最终插入确认仍归 M11 |

## 最终回归

[最终全量日志](../logs/acceptance.log)共 156 项，155 项通过，1 项失败，无错误或跳过。唯一失败为下述符号分类悬停测试。首批涉及的 11 个测试模块共 81 项在本次全量运行中通过。未重新构建安装包、未验证实际 Word 加载项与物理快捷键抢占。不可据此升级发布验证基线。

前一次[定向测试](../logs/target-final.log)中 81 项有 1 项滚动超时。[新增断言](../logs/scrollRed.log)证实加载前的默认滚动范围为 0 至 99。现已将初始范围和换稿范围清零，待当前修订的宽度返回后再启用。最终全量运行中滚动及剪贴板测试均通过。

复测环境为独立 PowerShell 会话，使用以下命令运行同一测试集。以下选项仅供隔离的本地测试使用。

~~~powershell
$env:FORMULA_STUDIO_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QUICK_BACKEND = 'software'
$env:QTWEBENGINE_CHROMIUM_FLAGS = '--single-process --disable-background-timer-throttling --disable-renderer-backgrounding --disable-gpu --disable-gpu-compositing --disable-features=Vulkan'
$env:QTWEBENGINE_DISABLE_SANDBOX = '1'
$env:PYTHONUTF8 = '1'
.venv/Scripts/python -m unittest discover -s tests -v
~~~

## 修复与复测过程

- [全量日志](../logs/full-final.log)记录 156 项，153 通过、2 失败、1 错误。早期多进程 WebEngine 回归曾超时，完整一轮改用离屏软件渲染和 Chromium 单进程。图形上下文警告仍存在。
- test_stale_clipboard 初次因启动同步定时器未结束而走同步路径，测试未取得异步回调。修正测试前置条件后[单独复测通过](../logs/docFinal.log)。
- test_clear_button_and_horizontal_scroll 在全量运行中等待滚动位置超时，[独立运行的三个预览用例通过](../logs/ocrCheck.log)。尚不能认定时序波动已消除。
- test_category_menus_open_on_hover_and_switch 要求悬停时调用 showMenu。工作树原有 symbol_panel.py 已移除悬停逻辑，本轮保留现有交互与原测试，未将此项标为通过。
