# Formula Studio V2.5.7

作者：ZJL　EMail：zjlchn@qq.com

Windows 本地公式编辑、图片识别与 Word 原生公式转换工具。原工程保存在上一级“第1版”，本目录为第2版最终工程。

> 本仓库为**源码工程**：不含模型权重（`models/`）、构建产物（`dist/`、`build/`）与开发环境（`.venv/`）。识别模型请运行 `下载识别模型.bat` 获取；完整独立软件（离线安装器 / 便携版）请按下方「重建独立软件」章节构建。

宣传简介见同目录的[软件功能简介.md](软件功能简介.md)。

## 启动和交付

推荐使用 `dist/交付包-2.5.7` 中的 2.5.7离线安装程序，或解压同目录的 `FormulaStudio-2.5.7-Windows-x64-Portable.zip`。无需安装 Python，已包含 Pix2Text 识别模型、CUDA 12.8 运行库、公式编辑组件、Word 加载项和离线说明书，安装后约 3.7 GiB。也可直接运行 `dist/2.5.7/FormulaStudio/FormulaStudio.exe`，并保留完整目录。

最终源码包：`dist/FormulaStudio-V2.5.7-final-source.zip`，包含构建配置、安装脚本和逐文件 SHA-256 清单，不包含开发环境、模型、个人设置和草稿。旧版 V2.5.3、V2.1.0 源码包保留供回溯。

独立软件的设置、草稿与日志存放于 `%LOCALAPPDATA%/FormulaStudio`；卸载保留用户数据。源代码运行仍可使用“启动程序.bat”，开发环境安装步骤见原有批处理。源码模式数据在本工程 `data` 目录，日志在该数据目录的 `logs` 子目录。

统一“系统设置”页面管理字体、CPU/CUDA、自动分行、源码默认显示、草稿恢复、缩放、模型路径与 Office 转换组件路径，可打开环境诊断、数据目录及说明书。保存后应用，设备快捷选择与设置中心保持同步。

Word 原生 RTF、OMML 和 DOCX 转换需要本机 Office 的 MML2OMML.XSL，或在设置中心指定合法取得的转换组件目录，程序不分发 Office 文件。兼容目标为 Windows 10（2004 及以上）/11 x64、Word 2013+；具体实测范围见 `docs/独立软件兼容性与交付报告.md`。

本版单独使用 `dist/交付包-2.5.7`，上一版交付文件保持原位置。

完整说明书位于 `assets/help/index.html` 和 `docs/FormulaStudio-2.5.7-使用说明书.pdf`（PDF 由 `tools/render_manual.py` 渲染，文件名版本取自 `docs/版本与验证基线.json` 的 `manual_version`），安装后也可通过帮助菜单或设置中心打开。

## 公式编辑

- 点击公式直接输入，方向键移动，Tab切换空位，Ctrl+Z撤销。
- 分类模板保留示例字母；快捷分数、根号、积分和矩阵提供可填写方框。
- “换行”在矩阵中增加行，“增列”在当前列右侧为所有行增加带方框的新列；增列可撤销和重做。
- LaTeX源码默认展开，与公式双向同步。未完成代码保留，暂时锁定公式区，修正后恢复。
- 支持字号、显示缩放、LaTeX文件打开保存，以及LaTeX、MathML、OMML、DOCX、SVG、PNG导出。
- 帮助菜单有使用说明和作者信息。

## 图片识别与校正

支持打开图片、剪贴板图片、Ctrl+Alt+Z 区域截图；使用内置 Pix2Text 模型，支持 CPU 或 CUDA。截图会隐藏主窗口，松开鼠标后自动识别，无需再点“识别”。全局快捷键在设置中心可改（需含 Ctrl/Alt/Shift/Win 之一，按键为字母、数字或 F1–F24）；首次启动会检测占用情况，冲突时提示进入设置，可改用其他组合键或选择“强制占用”（以底层键盘钩子拦截该组合键，其他程序将收不到），详见 `app/hotkey.py`。CUDA 模式使用 onnxruntime-gpu 的 CUDAExecutionProvider，要求 NVIDIA 驱动不低于 527.41（建议 570 及以上）、计算能力 5.0–12.0、至少约 1 GB 可用显存；该提供器仍依赖 CUDA 12 运行库与 cuDNN 9，源码版由 `requirements-ocr.txt` 的 nvidia wheel 提供，独立版把同样的 DLL 打包在 `_internal/nvidia`，用户无需安装 CUDA Toolkit 或配置 PATH。缺少时自动回退 CPU 并在识别页与状态栏提示，不再让整行识别失败。安装前可用 `tools/check_environment.py` 或 `nvidia-smi` 判断是否满足，条件见离线说明书第 01 章。多行自动分割适合单列且行间留白明确的公式图片；分段函数、紧密排列或复杂页面应取消自动分行，或先裁剪图片。

识别页左侧显示原图，右侧公式可直接编辑，下方LaTeX双向同步。长公式用底部横向滚动条查看。可视化修改会同步更新 LaTeX 源码。“清空”清除代码和公式，保留原图。

识别结果需要人工核对，单模型识别不能保证每张图片正确，应结合原图、可视化编辑与源码校正。

## Word复制与导出

Word 的「公式」选项卡提供插入公式、选区 LaTeX 转公式和公式转 LaTeX，三个命令的名称上方各有公式图标。图片识别和区域截图在桌面版完成，校正后可复制到 Word。

桌面编辑器打开时，按截图快捷键会先隐藏编辑器，再显示截图选区。Word 引擎占用同一快捷键时，也会把截图交给桌面编辑器。

点击“复制 MathML（Word）”后在Word正文按Ctrl+V，得到原生可编辑公式；也可导出DOCX。编辑页Ctrl+Shift+W复制Word公式，Ctrl+Shift+L复制LaTeX。

矩阵及显式自适应括号保留增高结构；普通lim和operatorname*{lim}保留下方条件；默认求和与乘积使用上下限，显式nolimits和textstyle仍使用侧标。空位导出为可见方框，编辑源码仍保留可填写空位。结构错误和不支持的命令会报错，保留原剪贴板。

Word字体默认Cambria Math；设置影响结构化导出与Word复制。MathLive编辑、MathJax图片输出和Word各用自身排版引擎，字形和间距可能不同。MathType OLE对象回调、旧MathType对象格式、WPS和所有Office版本的完全兼容不在本版验证范围。

## 内容恢复

正常退出时只提交有变化的草稿。已有不同版本时可另存或取消。编辑页和识别页分别原子保存到 `data/draft.tex`、`data/ocr_draft.tex`，下次启动恢复。保存失败时窗口保留。损坏编码的草稿备份为 `*.invalid-*.tex`。

新建或打开其他公式前，上一份非空编辑内容保存在 `data/previous-draft.tex`，可通过文件菜单重新打开。这些都是单份恢复文件，不是完整历史记录；重要内容请另存为LaTeX或DOCX。原始图片不随草稿保存。

## 复核与验证

`docs/独立软件兼容性与交付报告.md` 记录交付范围与实测边界；`docs/版本与验证基线.json` 声明当前产品版本与最近一次完整验证版本，`tools/finalize_delivery.py` 会用两者交叉校验，版本号不一致时直接失败。`docs/最终版复核报告.md` 和其他 V2.0.x 文件为历史过程记录。

V2.5.7 增加设置冲突检查、草稿保护、识别结果替换确认和撤销，过滤过期回调。源码包包含 Word 加载项工程及构建脚本。2.5.5 的兼容性与实测数据保留为历史记录，2.5.7 的验证范围见兼容性与交付报告。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m compileall -q app tools tests
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe tools/check_environment.py --json
.\.venv\Scripts\python.exe tools/verify_cuda_v250.py
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/verify_final_word.py
.\.venv\Scripts\python.exe tools/build_release.py
```

工具配置在 `pyproject.toml`（ruff 仅启用语法错误与未定义名规则）。CI 配置在 `.github/workflows/ci.yml`：Windows + Python 3.12 下执行编译检查、ruff 与 unittest；需要 Office 的转换用例由 `tests/office_support.py` 自动跳过，缺少 `.venv` 时启动脚本用例同样跳过。

Word验证脚本使用独立隐藏实例并恢复剪贴板。WebEngine测试需允许启动渲染子进程。

本地第三方脚本、字体、模型遵循各自许可。MathLive的本地修补范围见 `assets/mathlive/PATCHES.md`，上游来源和原包完整性值见UPSTREAM.json，MIT许可保留在同目录。

Pix2Text-MFR-1.5 模型卡标注 MIT。再分发及商业用途前请核对 `assets/licenses/MODEL-LICENSE-NOTES.txt` 和安装包内的第三方许可。当前 EXE 与安装器未购买代码签名证书，未作数字签名。

## 重建独立软件

在已有运行环境中安装 `requirements-build.txt`，执行 PyInstaller 后暂存离线资源，再用 Inno Setup 6 编译安装器：

```powershell
$releaseVersion = .\.venv\Scripts\python.exe -c "from app import __version__; print(__version__)"
.\.venv\Scripts\python.exe tools/render_manual.py
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath "dist/$releaseVersion" --workpath "build/$releaseVersion/pyinstaller" FormulaStudio.spec
$env:FORMULA_STUDIO_DIST = (Resolve-Path "dist/$releaseVersion/FormulaStudio").Path
powershell.exe -NoProfile -ExecutionPolicy Bypass -File addin/build.ps1 -CreateCertificate
$releaseAddin = (Resolve-Path 'addin/FormulaStudio.WordAddin/bin/Release').Path
$desktopAddin = New-Item -ItemType Directory -Force (Join-Path $env:FORMULA_STUDIO_DIST 'Addin')
Get-ChildItem $releaseAddin -File | Where-Object Extension -In '.dll','.vsto','.manifest' | Copy-Item -Destination $desktopAddin.FullName
.\.venv\Scripts\python.exe tools/stage_standalone.py
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" "/DAddinBuild=$releaseAddin" 'installer/FormulaStudio.iss'
.\.venv\Scripts\python.exe tools/package_portable.py
.\.venv\Scripts\python.exe tools/verify_final_word.py
.\.venv\Scripts\python.exe tools/finalize_delivery.py
```
