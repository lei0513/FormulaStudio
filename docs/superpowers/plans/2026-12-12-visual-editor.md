# 第2版可视化公式编辑器实施计划

**Goal:** 在第2版直接编辑公式并复制到 Word 为原生公式。
**Architecture:** PySide6 + 本地 MathLive + QWebChannel；保留现有源码、MathJax 导出和 Word 转换链。
**Spec:** ../specs/2026-12-12-visual-editor-design.md

## 全局约束
第1版归档；新源码位于第2版；保留 OCR；运行无需 CDN；不实现 OLE。

## Review Focus
加载前输入、源码同步递归、占位符导出、矩阵嵌套与多行输入、复制瞬间的最新内容。

## Task 1: 归档与运行环境
- [x] 将旧工程移至第1版，将源码复制到第2版。
- [x] 复制模型；调整启动器以支持本机归档环境和独立安装。

## Task 2: 可视化编辑面板
- [x] 新建 tests/test_visual_editor.py，验证实际编辑、模板填空、撤销和源码通知；先运行确认失败。
- [x] 新建 app/ui/visual_editor.py 和 assets/editor.html，通过 QWebChannel 发出 latexChanged 并提供 set_latex、insert、command、snapshot 接口。
- [x] 将本地 MathLive 及字体打包并验证编辑测试通过。

## Task 3: 界面与 Word
- [x] 修改 app/ui/main.py：顶部紧凑工具区、可折叠源码、中央可视化公式；保留后台 MathJax 用于图片导出。
- [x] 模板插入、撤销、字号在可视化焦点时操作结构；源码操作保持原有行为。
- [x] 新增文件打开保存和关闭保存提示；复制 Word 前读取当前内容。
- [x] 运行全部 unittest、环境与启动检查、Word 实际复制测试；检查界面截图。

## 执行记录
本目录不是 Git 仓库，按用户指定的第2版目录隔离实施；不创建额外工作树或提交。用户已明确要求制作所选版本，直接执行。

最终结果：65项测试通过（进程退出0），编译检查与依赖检查通过，Word 2013三类可视化输入均粘贴为原生公式。独立复核发现的未同步源码覆盖已由失败回归证明并修正。详见 docs/第2版验收记录.md。
