# Formula Studio 能力地图

2026-12-17 · V2.5.6 工作树 · 模块边界、依赖及建设顺序已确认。首批差异规格已确认（2026-12-17）。

目标是保护从输入、识别校正到 Word 输出的公式内容。能力划分不要求调整物理目录。依赖指向能力提供方。仅链接已编写的规格。

| 编号 | 稳定标识 | 责任边界 | 依赖 |
|---|---|---|---|
| M01 | [runtime-config](SPEC-runtime-config.md) | 路径、配置、设备与快捷键生效状态 | 无 |
| M02 | [data-storage](SPEC-data-storage.md) | 文件、草稿、恢复、写入冲突 | M01 |
| M03 | formula-conversion | LaTeX、MathML、OMML、RTF 结构转换 | M01 |
| M04 | ocr-recognition | 图片处理、分行、推理、设备回退 | M01 |
| M05 | [document-state](SPEC-document-state.md) | 文档身份、版本、修改状态、替换与撤销 | M02 |
| M06 | visual-editor | 可视化编辑、源码同步、模板及光标 | M03、M05 |
| M07 | ocr-review | 图文校正、识别结果交接及冲突提示 | M04、M05、M06 |
| M08 | formula-export | 剪贴板、DOCX、SVG、PNG 输出 | M03、M05 |
| M09 | engine-service | 进程通信、任务生命周期、服务状态 | M02、M03、M04 |
| M10 | desktop-workspace | 页面、菜单、截图及桌面交互 | M06、M07、M08 |
| M11 | word-addin | Word 命令、插入及选区转换 | M09、M10 |
| M12 | release-quality | 测试、构建、安装、兼容及发布证据 | M01 至 M11 |

建设顺序为 M01 → M02 →（M03、M04、M05）→（M06、M07、M08）→（M09、M10、M11）→ M12。同组内仍遵循表中依赖。每个模块独立验证，M12 汇总跨模块验收。首批 M01 → M02 → M05 覆盖数据保护主线。

## 评审依据

- [README](../README.md) 与[编辑器设计](../docs/superpowers/specs/2026-12-12-visual-editor-design.md)记录既有行为。Word 入口以[当前 Ribbon](../addin/FormulaStudio.WordAddin/Ribbon/FormulaStudioRibbon.xml)为准，历史方案不能证明入口仍开放。
- [验证基线](../docs/版本与验证基线.json)记录产品 2.5.6、最近完整验证版本 2.5.5。规格中的验收目标不代表已经通过。
- 按“条目编号、源码版本、环境、测试名称、结果、证据路径”追踪。通过、失败、跳过、未测分别记录。首批不改模型、Office 接口、安装路径和数据格式。

## 首批共用约定

Windows x64、Python 3.12、PySide6、Qt WebEngine、MathLive。各规格继承本节。在已安装工程依赖的独立 PowerShell 会话中，从 FormulaStudio 根目录先设置隔离目录，再执行各模块命令。全量回归与静态检查命令如下。

```powershell
$env:FORMULA_STUDIO_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
python -m unittest discover -s tests -v
python -m ruff check app tests
```

沿用 Python 类名 PascalCase、方法及配置键 snake_case。现有[草稿接口](../app/drafts.py)调用示例为 `text = load_draft(data_dir / "draft.tex")`。新增逻辑应单独表达错误分支，避免将读取失败视为成功加载空文档。测试不得读写个人草稿。
