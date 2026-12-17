> 此文档为原始版本开发存档；当前用户已要求删除 Word 批量转换、历史收藏和全部 PDF 功能。当前范围与操作以 README.md 为准。

# Formula Studio V1.2.0 实施计划

目标：按分享说明完成 Windows 本地公式工具。用户已授权直接开发，由当前会话连续执行。
架构：PySide6 桌面；转换、文档处理、SQLite 历史、OCR 适配器与界面分离。
技术：Python 3.12（本机现有版本），PySide6、latex2mathml、Office XSLT、python-docx、Pillow、PyMuPDF；可选 pix2tex/Pix2Text。
说明来源：https://chatgpt.com/share/6b1be280-b068-83ea-8046-c1c97080ef32

约束：中文浅色界面；无付费 API；日常离线；原生 OMML；Latin Modern Math 默认字体；保留源文件。
风险验证：不支持的 OMML 结构必须报错；批量写入不能覆盖源文件；历史特殊字符查询；未安装模型明确提示；PDF 多页资源上限。

## 阶段一 V1.0.0
- [x] 先写转换测试（分数、根号、上下标、积分、矩阵、非法输入），观察失败。
- [x] 实现 app/converters/core.py：latex_to_mathml、latex_to_omml、omml_to_latex。
- [x] 实现 app/documents.py：export_docx、extract_docx；往返与真实 XML 验证。
- [x] 公式编辑、延迟预览、符号模板、格式导出、Word COM、剪贴板、图片和截图输入。

## 阶段二 V1.1.0
- [x] 先写 SQLite 历史、搜索与收藏测试。
- [x] 实现 app/storage.py；批量提取/替换与字体统一，保护源文件。
- [x] 托盘、Windows 全局快捷键、设置持久化。

## 阶段三 V1.2.0
- [x] 先写多区域分割、比对、模型缺失与 PDF 测试。
- [x] 实现 app/ocr/service.py：本地 pix2tex 与 Pix2Text，CPU/CUDA，区域顺序与模型比对。
- [x] PDF 页面渲染、区域识别、结果人工校正与导出。
- [x] 安装与启动脚本、模型部署脚本、完整测试和界面冒烟检查，记录未验证环境。

每阶段运行相关测试；最终运行全套测试与 compileall。模型未成功部署时不得宣称 OCR 实测通过。


## 执行记录与裁定

- 用户明确授权按说明直接开发，当前会话连续实施，独立审查由 requesting-code-review 技能要求触发。
- 本机 Python 3.12，采用项目 .venv，不修改系统依赖。
- Office 2013 自带 XSLT 用于转换，不复制分发 Office 文件。
- Pix2Text 模型仅提供 ONNX 权重；optimum 与当前 torch 的导出 API 不兼容，改为直接 ONNX Runtime encoder/decoder 贪心解码，实际 CPU 推理通过。
- PDF 初版采用本地页面渲染与空白分行。正文/复杂版面不自动分类，UI 与 README 已说明需截图选区；后续可扩展专用检测模型。
- 全局快捷键固定 Ctrl+Alt+A，发生冲突时提示，提供按钮操作。
- 19 项自动化测试通过；Word 15.0 实测 4 个原生公式；两种 OCR CPU 推理完成。CUDA 无硬件，未实测。
- 独立审查四项问题已复现并修复；界面截图已检查。详见 docs/验证记录.md。
