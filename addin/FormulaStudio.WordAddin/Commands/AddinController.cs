using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using FormulaStudio.WordAddin.Engine;
using FormulaStudio.WordAddin.Ui;
using FormulaStudio.WordAddin.WordHost;
using Microsoft.Win32;

namespace FormulaStudio.WordAddin.Commands
{
    /// <summary>
    /// 所有 Ribbon 命令的实现。纪律：
    /// 1) 引擎调用一律在后台线程，Word 对象模型一律在 Word 主线程（通过 Post 切回）；
    /// 2) 每个入口包 try/catch，异常只写日志并弹提示，不跨 COM 边界；
    /// 3) 插入失败时退化为“公式已在剪贴板”，让用户手动 Ctrl+V。
    /// </summary>
    internal sealed class AddinController : IDisposable
    {
        private const string SlotEditing = "editing";
        private const string SlotOcr = "ocr";
        private const string SlotPrevious = "previous";
        private const string AddinKeyPath = @"Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin";

        private readonly ThisAddIn _addin;
        private readonly Control _dispatcher;
        private readonly EngineSession _session;
        private List<FormulaBlock> _lastBlocks = new List<FormulaBlock>();
        private FormulaStudioRibbon _ribbon;
        private string _status = "引擎：按需启动";
        private bool _busy;
        private bool _disposed;

        internal AddinController(ThisAddIn addin, Control dispatcher)
        {
            _addin = addin;
            _dispatcher = dispatcher;
            _session = new EngineSession(addin.WordVersion(), CultureInfo.CurrentUICulture.Name);
            _session.Notification += OnNotification;
            AddinLog.Info("控制器就绪，管道 " + _session.PipePath);
        }

        internal string StatusLine
        {
            get { return _status; }
        }

        internal bool Busy
        {
            get { return _busy; }
        }

        internal void AttachRibbon(FormulaStudioRibbon ribbon)
        {
            // 不在 Word 启动时拉起引擎（§3.1）：这里只记录 Ribbon，状态等第一次使用时再刷新。
            _ribbon = ribbon;
            Invalidate();
        }

        #region 识别

        internal void ScreenshotRecognize()
        {
            if (!CheckDocument())
            {
                return;
            }
            string document = WordIntegration.ActiveDocumentFullName(_addin.Application);
            if (string.IsNullOrEmpty(document))
            {
                Notify("无法确定截图公式的目标文档。");
                return;
            }
            SetBusy("正在启动截图识别…");
            Background("截图识别", delegate
            {
                _session.EnsureReady();
                Post(delegate
                {
                    UpdateEngineStatus();
                    SetStatus("请框选屏幕上的公式区域，识别结果会直接插入光标处");
                });
                _session.TriggerScreenshotCapture(document);
            });
        }

        internal void PasteImageRecognize()
        {
            if (!CheckDocument())
            {
                return;
            }
            if (!Clipboard.ContainsImage())
            {
                Notify("剪贴板里没有图片。可以先截图到剪贴板，或用“打开图片识别”选择文件。");
                return;
            }
            string path;
            try
            {
                using (Image image = Clipboard.GetImage())
                {
                    if (image == null)
                    {
                        Notify("读取剪贴板图片失败。");
                        return;
                    }
                    path = SaveTempImage(image);
                }
            }
            catch (Exception ex)
            {
                Notify("读取剪贴板图片失败：" + ex.Message);
                return;
            }
            RecognizeAndInsert(path, "粘贴图片识别");
        }

        internal void OpenImageRecognize()
        {
            if (!CheckDocument())
            {
                return;
            }
            using (var dialog = new OpenFileDialog())
            {
                dialog.Title = "选择公式图片";
                dialog.Filter = "图片文件|*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.gif|所有文件|*.*";
                if (dialog.ShowDialog() != DialogResult.OK)
                {
                    return;
                }
                RecognizeAndInsert(dialog.FileName, "打开图片识别");
            }
        }

        internal void InsertLastRecognized()
        {
            if (!CheckDocument())
            {
                return;
            }
            if (_lastBlocks.Count > 0)
            {
                InsertBlocks(_lastBlocks, "插入上次识别结果");
                return;
            }
            SetBusy("正在读取识别草稿…");
            Background("插入上次识别结果", delegate
            {
                string text = _session.LoadDraft(SlotOcr);
                List<string> formulas = string.IsNullOrWhiteSpace(text)
                    ? new List<string>()
                    : WordIntegration.ExtractFormulas(text);
                if (formulas.Count == 0)
                {
                    Post(delegate { Notify("还没有识别结果，识别草稿也是空的。"); });
                    return;
                }
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { InsertBlocks(blocks, "插入识别草稿"); });
            });
        }

        private void RecognizeAndInsert(string imagePath, string title)
        {
            SetBusy(title + "：正在识别…");
            Background(title, delegate
            {
                List<string> formulas = _session.Recognize(imagePath, true);
                if (formulas.Count == 0)
                {
                    Post(delegate { Notify("没有识别到公式，换一张更清晰、裁掉多余背景的截图通常更好。"); });
                    return;
                }
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { InsertBlocks(blocks, "插入识别结果"); });
            });
        }

        private static string SaveTempImage(Image image)
        {
            // 与 §2.3 一致：图片走 %LOCALAPPDATA%\FormulaStudio\ipc 临时文件，引擎读完即删。
            string directory = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "FormulaStudio", "ipc");
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, Guid.NewGuid().ToString("N") + ".png");
            image.Save(path, ImageFormat.Png);
            return path;
        }

        #endregion

        #region 插入与互转

        internal void InsertFormula()
        {
            if (!CheckDocument())
            {
                return;
            }
            string executable = EngineSession.LocateDesktopApp();
            if (executable == null)
            {
                // 桌面版编辑器未安装：退化为内嵌 LaTeX 输入框，保证仍能插入。
                InsertFormulaInline();
                return;
            }
            AddinLog.Info("插入公式：打开桌面版编辑器 " + executable);
            string resultFile = Path.Combine(
                Path.GetTempPath(), "FormulaStudio.insert." + Guid.NewGuid().ToString("N") + ".tex");
            SetBusy("公式编辑器已打开，可直接插入或关闭后插入…");
            Background("插入公式", delegate
            {
                RunEditorInsertLoop(executable, resultFile);
            });
        }

        private void InsertFormulaInline()
        {
            string latex;
            using (var editor = new EditorForm())
            {
                if (editor.ShowDialog() != DialogResult.OK)
                {
                    return;
                }
                latex = editor.Latex;
            }
            InsertLatexAtCursor(latex, "插入公式");
        }

        private void InsertLatexAtCursor(string latex, string undoLabel)
        {
            List<string> formulas = WordIntegration.ExtractFormulas(latex);
            if (formulas.Count == 0)
            {
                Notify("没有可插入的公式。");
                return;
            }
            SetBusy("正在把 LaTeX 转换为 Word 公式…");
            Background(undoLabel, delegate
            {
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { InsertBlocks(blocks, undoLabel); });
            });
        }

        private void RunEditorInsertLoop(string executable, string resultFile)
        {
            var startInfo = new ProcessStartInfo(executable)
            {
                UseShellExecute = false,
                WorkingDirectory = Path.GetDirectoryName(executable),
                Arguments = "--insert-mode --result \"" + resultFile + "\"",
            };
            using (Process process = Process.Start(startInfo))
            {
                if (process == null)
                {
                    Post(delegate { Notify("无法启动公式编辑器。"); });
                    return;
                }
                DateTime lastWrite = DateTime.MinValue;
                string lastInserted = null;
                while (!process.WaitForExit(150))
                {
                    string latex = ReadEditorResult(resultFile, ref lastWrite);
                    if (latex != null && latex != lastInserted)
                    {
                        lastInserted = latex;
                        InsertEditorLatex(latex);
                    }
                }
                string final = ReadEditorResult(resultFile, ref lastWrite);
                if (final != null && final != lastInserted)
                {
                    InsertEditorLatex(final);
                }
                try { File.Delete(resultFile); }
                catch (Exception ex) { AddinLog.Warn("清理编辑器结果文件失败：" + ex.Message); }
                Post(delegate { SetStatus("公式编辑器已关闭"); });
            }
        }

        private static string ReadEditorResult(string path, ref DateTime lastWrite)
        {
            if (!File.Exists(path))
            {
                return null;
            }
            DateTime write = File.GetLastWriteTimeUtc(path);
            if (write == lastWrite)
            {
                return null;
            }
            lastWrite = write;
            try
            {
                return File.ReadAllText(path, Encoding.UTF8);
            }
            catch (Exception)
            {
                return null;
            }
        }

        private void InsertEditorLatex(string latex)
        {
            if (string.IsNullOrWhiteSpace(latex))
            {
                return;
            }
            List<string> formulas = WordIntegration.ExtractFormulas(latex);
            if (formulas.Count == 0)
            {
                Post(delegate { Notify("公式编辑器没有返回可插入的公式。"); });
                return;
            }
            List<FormulaBlock> blocks = _session.ToMathMl(formulas);
            Post(delegate { InsertBlocks(blocks, "插入公式"); });
        }

        internal void InsertSymbol(string latex)
        {
            if (string.IsNullOrWhiteSpace(latex))
            {
                return;
            }
            if (!CheckDocument())
            {
                return;
            }
            SetBusy("正在插入公式结构…");
            Background("插入公式结构", delegate
            {
                List<FormulaBlock> blocks = _session.ToMathMl(new List<string> { latex });
                Post(delegate { InsertBlocks(blocks, "插入公式结构"); });
            });
        }

        internal void LatexToFormula()
        {
            if (!CheckDocument())
            {
                return;
            }
            string text;
            try
            {
                text = WordIntegration.SelectionText(_addin.Application);
            }
            catch (Exception ex)
            {
                Notify("读取选区失败：" + ex.Message);
                return;
            }
            List<string> formulas = WordIntegration.ExtractFormulas(text);
            if (formulas.Count == 0)
            {
                Notify("请先选中 LaTeX 文本，例如 $x^{2}+1$ 或 \\frac{a}{b}。");
                return;
            }
            string documentName = WordIntegration.ActiveDocumentName(_addin.Application);
            SetBusy("正在把 LaTeX 转换为 Word 公式…");
            Background("选区 LaTeX 转公式", delegate
            {
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { ReplaceSelectionWithBlocks(blocks, documentName); });
            });
        }

        internal void FormulaToLatex()
        {
            if (!CheckDocument())
            {
                return;
            }
            List<string> omml;
            try
            {
                omml = WordIntegration.SelectionOmml(_addin.Application);
            }
            catch (FormulaInsertException ex)
            {
                Notify(ex.Message);
                return;
            }
            if (omml.Count == 0)
            {
                Notify("选中的内容里没有 Word 原生公式。若想转换 LaTeX 文本，请用“选区 LaTeX 转公式”。");
                return;
            }
            string documentName = WordIntegration.ActiveDocumentName(_addin.Application);
            SetBusy("正在把 Word 公式转换为 LaTeX…");
            Background("公式转 LaTeX", delegate
            {
                var parts = new List<string>();
                foreach (string item in omml)
                {
                    parts.Add(_session.FromOmml(item));
                }
                string latex = string.Join(Environment.NewLine + Environment.NewLine, parts.ToArray());
                Post(delegate { ReplaceSelectionWithText(latex, documentName); });
            });
        }

        internal void ClipboardFormula()
        {
            if (!CheckDocument())
            {
                return;
            }
            if (!Clipboard.ContainsText())
            {
                Notify("剪贴板里没有文本，请先复制 LaTeX 源码。");
                return;
            }
            List<string> formulas = WordIntegration.ExtractFormulas(Clipboard.GetText());
            if (formulas.Count == 0)
            {
                Notify("剪贴板内容不是可识别的 LaTeX。");
                return;
            }
            SetBusy("正在插入剪贴板公式…");
            Background("插入剪贴板公式", delegate
            {
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { InsertBlocks(blocks, "插入剪贴板公式"); });
            });
        }

        internal void ExportDocx()
        {
            if (!CheckDocument())
            {
                return;
            }
            var formulas = new List<string>();
            foreach (FormulaBlock block in _lastBlocks)
            {
                if (!string.IsNullOrEmpty(block.Latex))
                {
                    formulas.Add(block.Latex);
                }
            }
            if (formulas.Count == 0)
            {
                string text;
                try
                {
                    text = WordIntegration.SelectionText(_addin.Application);
                }
                catch (Exception ex)
                {
                    Notify("读取选区失败：" + ex.Message);
                    return;
                }
                formulas = WordIntegration.ExtractFormulas(text);
                if (formulas.Count == 0)
                {
                    Notify("没有可导出的公式：请先识别一次，或选中 LaTeX 文本。");
                    return;
                }
            }

            string path;
            using (var dialog = new SaveFileDialog())
            {
                dialog.Title = "导出为 DOCX";
                dialog.Filter = "Word 文档|*.docx";
                dialog.FileName = "公式导出.docx";
                if (dialog.ShowDialog() != DialogResult.OK)
                {
                    return;
                }
                path = dialog.FileName;
            }

            int count = formulas.Count;
            SetBusy("正在导出 DOCX…");
            Background("导出 DOCX", delegate
            {
                _session.ExportDocx(formulas, path);
                Post(delegate
                {
                    SetStatus("已导出 " + count + " 个公式：" + path);
                    Notify("已导出 " + count + " 个公式：" + Environment.NewLine + path);
                });
            });
        }

        private void ReplaceSelectionWithBlocks(List<FormulaBlock> blocks, string documentName)
        {
            if (!CheckDocument())
            {
                return;
            }
            if (!SameDocument(documentName))
            {
                return;
            }
            try
            {
                WordIntegration.ReplaceSelectionWithBlocks(_addin.Application, blocks, "LaTeX 转公式");
                _lastBlocks = new List<FormulaBlock>(blocks);
                SetStatus("已替换为 " + blocks.Count + " 个 Word 原生公式");
            }
            catch (FormulaInsertException ex)
            {
                ReportInsertFailure(ex);
            }
        }

        private void ReplaceSelectionWithText(string latex, string documentName)
        {
            if (!CheckDocument())
            {
                return;
            }
            if (!SameDocument(documentName))
            {
                return;
            }
            try
            {
                WordIntegration.ReplaceSelectionWithText(_addin.Application, latex, "公式转 LaTeX");
                SetStatus("已把选中的公式转换为 LaTeX 文本");
            }
            catch (FormulaInsertException ex)
            {
                ReportInsertFailure(ex);
            }
        }

        #endregion

        #region 编辑与草稿

        internal void OpenEditor()
        {
            string executable = EngineSession.LocateExecutable();
            if (executable == null)
            {
                Notify("找不到 FormulaStudio.exe，请重新运行 Formula Studio 安装程序。");
                return;
            }
            if (Launch(executable))
            {
                SetStatus("已打开 Formula Studio 桌面版");
            }
        }

        internal void OpenSettings()
        {
            OpenEditor();
        }

        internal void RestoreEditingDraft()
        {
            RestoreDraft(SlotEditing, "编辑草稿");
        }

        internal void RestoreOcrDraft()
        {
            RestoreDraft(SlotOcr, "识别草稿");
        }

        private void RestoreDraft(string slot, string label)
        {
            if (!CheckDocument())
            {
                return;
            }
            SetBusy("正在读取" + label + "…");
            Background("恢复" + label, delegate
            {
                string text = _session.LoadDraft(slot);
                if (string.IsNullOrWhiteSpace(text))
                {
                    Post(delegate { Notify(label + "是空的。"); });
                    return;
                }
                List<string> formulas = WordIntegration.ExtractFormulas(text);
                List<FormulaBlock> blocks = _session.ToMathMl(formulas);
                Post(delegate { InsertBlocks(blocks, "恢复" + label); });
            });
        }

        internal void SaveDraft()
        {
            if (!CheckDocument())
            {
                return;
            }
            List<string> omml;
            try
            {
                omml = WordIntegration.SelectionOmml(_addin.Application);
            }
            catch (FormulaInsertException ex)
            {
                Notify(ex.Message);
                return;
            }
            if (omml.Count == 0)
            {
                Notify("请先选中 Word 原生公式，再保存为草稿。");
                return;
            }
            DialogResult confirm = MessageBox.Show(
                "保存会用选中的公式覆盖编辑草稿（draft.tex），继续吗？",
                "Formula Studio · 保存草稿", MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
            if (confirm != DialogResult.OK)
            {
                return;
            }
            SetBusy("正在保存草稿…");
            Background("保存草稿", delegate
            {
                var parts = new List<string>();
                foreach (string item in omml)
                {
                    parts.Add(_session.FromOmml(item));
                }
                _session.SaveDraft(SlotEditing, string.Join(Environment.NewLine + Environment.NewLine, parts.ToArray()));
                Post(delegate { SetStatus("已保存到编辑草稿"); });
            });
        }

        internal void ClearEditingDraft()
        {
            ClearDraft(SlotEditing, "编辑草稿");
        }

        internal void ClearOcrDraft()
        {
            ClearDraft(SlotOcr, "识别草稿");
        }

        internal void ClearPreviousDraft()
        {
            ClearDraft(SlotPrevious, "上次草稿");
        }

        private void ClearDraft(string slot, string label)
        {
            DialogResult confirm = MessageBox.Show(
                "确定清空" + label + "吗？", "Formula Studio", MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
            if (confirm != DialogResult.OK)
            {
                return;
            }
            SetBusy("正在清空" + label + "…");
            Background("清空" + label, delegate
            {
                _session.ClearDraft(slot);
                Post(delegate { SetStatus(label + "已清空"); });
            });
        }

        #endregion

        #region 工具

        internal void ShowEngineStatus()
        {
            SetBusy("正在读取引擎状态…");
            Background("引擎状态", delegate
            {
                var builder = new StringBuilder();
                try
                {
                    Dictionary<string, object> info = _session.EnsureReady();
                    Dictionary<string, object> hotkey = _session.HotkeyStatus();
                    builder.AppendLine("连接：已连接");
                    builder.AppendLine("管道：" + _session.PipePath);
                    builder.AppendLine("引擎版本：" + Json.Str(info, "engine_version"));
                    builder.AppendLine("协议版本：" + Json.Int(info, "protocol"));
                    builder.AppendLine("模型：" + (Json.Bool(info, "model_ready") ? "已就绪" : "缺失"));
                    builder.AppendLine("模型目录：" + Json.Str(info, "model_dir"));
                    builder.AppendLine("设备：" + Json.Str(info, "device"));
                    builder.AppendLine("数据目录：" + Json.Str(info, "data_dir"));
                    builder.AppendLine("功能：" + string.Join("，", Json.Strings(info, "features").ToArray()));
                    builder.AppendLine("全局热键：" + (Json.Bool(hotkey, "registered") ? "已注册 " : "未注册 ")
                        + Json.Str(hotkey, "text"));
                    string detail = Json.Str(hotkey, "detail");
                    if (!string.IsNullOrEmpty(detail))
                    {
                        builder.AppendLine("热键说明：" + detail);
                    }
                }
                catch (Exception ex)
                {
                    builder.AppendLine("连接：未连接");
                    builder.AppendLine(ex.Message);
                }
                builder.AppendLine();
                builder.AppendLine("加载项日志：" + AddinLog.FilePath);
                string body = builder.ToString();

                var actions = new List<Tuple<string, Action>>
                {
                    Tuple.Create<string, Action>("重启引擎", delegate { RestartEngine(); }),
                };
                Post(delegate
                {
                    UpdateEngineStatus();
                    using (var form = new StatusForm("Formula Studio · 引擎状态", "引擎状态", body, actions))
                    {
                        form.ShowDialog();
                    }
                });
            });
        }

        internal void ShowDiagnostics()
        {
            SetBusy("正在读取诊断信息…");
            Background("环境诊断", delegate
            {
                var builder = new StringBuilder();
                builder.AppendLine("Word：" + _addin.WordVersion() + "（" + (Environment.Is64BitProcess ? "x64" : "x86") + "）");
                builder.AppendLine("系统：" + Environment.OSVersion.VersionString);
                builder.AppendLine("运行时：" + Environment.Version);
                builder.AppendLine();
                try
                {
                    builder.AppendLine(Json.Pretty(_session.Diagnostics()));
                }
                catch (Exception ex)
                {
                    builder.AppendLine("诊断失败：" + ex.Message);
                }
                string body = builder.ToString();
                Post(delegate
                {
                    using (var form = new StatusForm("Formula Studio · 环境诊断", "环境诊断", body, null))
                    {
                        form.ShowDialog();
                    }
                });
            });
        }

        internal void RepairAddin()
        {
            int removed;
            try
            {
                removed = RepairRegistration(Assembly.GetExecutingAssembly().Location);
            }
            catch (Exception ex)
            {
                AddinLog.Error("修复加载项失败", ex);
                Notify("修复失败：" + ex.Message);
                return;
            }
            MessageBox.Show(
                "已重写加载项注册（LoadBehavior=3），并清理 " + removed + " 条 Word 禁用记录。"
                + Environment.NewLine + "请重启 Word 后生效。",
                "Formula Studio · 修复加载项", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        internal void ShowAbout()
        {
            string version = Assembly.GetExecutingAssembly().GetName().Version.ToString();
            MessageBox.Show(
                "Formula Studio 公式工具 " + version + Environment.NewLine
                + "截图识别、LaTeX 与 Word 原生公式互转。" + Environment.NewLine + Environment.NewLine
                + "识别与转换由同目录的 FormulaStudio.exe --engine 完成，" + Environment.NewLine
                + "加载项只负责 Word 侧的命令、插入与剪贴板保护。",
                "关于 Formula Studio", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        private void RestartEngine()
        {
            SetBusy("正在重启引擎…");
            Background("重启引擎", delegate
            {
                _session.Restart();
                Post(delegate
                {
                    UpdateEngineStatus();
                    SetStatus("引擎已重启");
                });
            });
        }

        private bool Launch(string executable)
        {
            try
            {
                Process.Start(new ProcessStartInfo(executable)
                {
                    UseShellExecute = true,
                    WorkingDirectory = Path.GetDirectoryName(executable),
                });
                return true;
            }
            catch (Exception ex)
            {
                AddinLog.Error("启动桌面版失败", ex);
                Notify("启动桌面版失败：" + ex.Message);
                return false;
            }
        }

        /// <summary>重写 HKCU 注册并清理 Word 的禁用列表（§5.5 的“修复加载项”）。</summary>
        private static int RepairRegistration(string addinAssemblyPath)
        {
            string directory = Path.GetDirectoryName(addinAssemblyPath) ?? string.Empty;
            string manifest = "file:///" + Path.Combine(directory, "FormulaStudio.WordAddin.vsto").Replace('\\', '/') + "|vstolocal";
            using (RegistryKey key = Registry.CurrentUser.CreateSubKey(AddinKeyPath))
            {
                if (key == null)
                {
                    throw new InvalidOperationException("无法写入注册表键：" + AddinKeyPath);
                }
                key.SetValue("FriendlyName", "Formula Studio 公式工具", RegistryValueKind.String);
                key.SetValue("Description", "截图识别、LaTeX 与 Word 原生公式互转", RegistryValueKind.String);
                key.SetValue("Manifest", manifest, RegistryValueKind.String);
                key.SetValue("LoadBehavior", 3, RegistryValueKind.DWord);
            }

            int removed = 0;
            foreach (string version in new[] { "15.0", "16.0" })
            {
                removed += RemoveDisabledEntries(
                    @"Software\Microsoft\Office\" + version + @"\Word\Resiliency\DisabledItems");
                removed += RemoveDisabledEntries(
                    @"Software\Microsoft\Office\" + version + @"\Word\Resiliency\StartupItems");
            }
            AddinLog.Info("已重写加载项注册并清理 " + removed + " 条禁用记录");
            return removed;
        }

        private static int RemoveDisabledEntries(string subKey)
        {
            int removed = 0;
            using (RegistryKey key = Registry.CurrentUser.OpenSubKey(subKey, true))
            {
                if (key == null)
                {
                    return 0;
                }
                foreach (string name in key.GetValueNames())
                {
                    var blob = key.GetValue(name) as byte[];
                    if (blob == null || !ContainsMarker(blob, "FormulaStudio"))
                    {
                        continue;
                    }
                    try
                    {
                        key.DeleteValue(name, false);
                        removed++;
                    }
                    catch (Exception)
                    {
                        // 被占用时跳过，下次再清。
                    }
                }
            }
            return removed;
        }

        private static bool ContainsMarker(byte[] blob, string marker)
        {
            try
            {
                string ascii = Encoding.ASCII.GetString(blob);
                string unicode = Encoding.Unicode.GetString(blob);
                return ascii.IndexOf(marker, StringComparison.OrdinalIgnoreCase) >= 0
                    || unicode.IndexOf(marker, StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch (Exception)
            {
                return false;
            }
        }

        #endregion

        #region 插入与引擎通知

        private void InsertBlocks(List<FormulaBlock> blocks, string undoLabel)
        {
            if (!CheckDocument())
            {
                return;
            }
            if (blocks == null || blocks.Count == 0)
            {
                Notify("没有可插入的公式。");
                return;
            }
            try
            {
                WordIntegration.InsertBlocks(_addin.Application, blocks, undoLabel);
                _lastBlocks = new List<FormulaBlock>(blocks);
                SetStatus("已插入 " + blocks.Count + " 个公式");
            }
            catch (FormulaInsertException ex)
            {
                ReportInsertFailure(ex);
            }
        }

        private void ReportInsertFailure(FormulaInsertException ex)
        {
            AddinLog.Error("插入公式失败", ex);
            string message = ex.Message;
            if (ex.ClipboardPrepared)
            {
                message += Environment.NewLine + Environment.NewLine
                    + "公式已放进剪贴板，可以在目标位置按 Ctrl+V 手动粘贴。";
            }
            Notify(message);
        }

        private void OnNotification(Dictionary<string, object> message)
        {
            string name = Json.Str(message, "event");
            if (name == "ocr.result")
            {
                Dictionary<string, object> data = Json.Dict(message, "data");
                string document = Json.Str(data, "document");
                if (string.IsNullOrEmpty(document))
                {
                    return;
                }
                var blocks = new List<FormulaBlock>();
                foreach (object item in Json.List(data, "blocks"))
                {
                    var block = item as Dictionary<string, object>;
                    if (block == null)
                    {
                        continue;
                    }
                    blocks.Add(new FormulaBlock
                    {
                        Latex = Json.Str(block, "latex"),
                        MathML = Json.Str(block, "mathml"),
                        RtfBase64 = Json.Str(block, "rtf_base64"),
                    });
                }
                Post(delegate
                {
                    string current = WordIntegration.ActiveDocumentFullName(_addin.Application);
                    if (!string.Equals(document, current, StringComparison.OrdinalIgnoreCase))
                    {
                        Notify("当前文档已变化。识别结果已保存到识别草稿。");
                        return;
                    }
                    InsertBlocks(blocks, "插入截图识别结果");
                });
                return;
            }
            if (name == "ocr.capture_ended")
            {
                string detail = Json.Str(Json.Dict(message, "data"), "message");
                Post(delegate { SetStatus(detail); });
                return;
            }
            if (name == "ocr.progress")
            {
                Dictionary<string, object> data = Json.Dict(message, "data");
                string stage = Json.Str(data, "stage");
                if (stage == "model_load")
                {
                    Post(delegate { SetStatus("正在加载识别模型…"); });
                }
                else if (stage == "inspected")
                {
                    Post(delegate { SetStatus("识别完成，正在插入公式…"); });
                }
            }
        }

        #endregion

        #region 同步入口（addin.Object 自动化验证用）

        internal EngineSession Session
        {
            get { return _session; }
        }

        internal string SyncHello()
        {
            Dictionary<string, object> info = _session.EnsureReady();
            UpdateEngineStatus();
            return string.Format(
                CultureInfo.InvariantCulture, "{0}|{1}|{2}|{3}|{4}",
                Json.Str(info, "engine_version"),
                Json.Int(info, "protocol"),
                Json.Bool(info, "model_ready") ? "ready" : "missing",
                Json.Str(info, "device"),
                Json.Str(info, "data_dir"));
        }

        internal string SyncHotkeyStatus()
        {
            _session.EnsureReady();
            Dictionary<string, object> hotkey = _session.HotkeyStatus();
            return string.Format(
                CultureInfo.InvariantCulture, "{0}|{1}|{2}",
                Json.Bool(hotkey, "registered") ? "registered" : "unregistered",
                Json.Str(hotkey, "text"),
                Json.Str(hotkey, "detail"));
        }

        internal string SyncInsertLatex(string latex)
        {
            List<string> formulas = WordIntegration.ExtractFormulas(latex ?? string.Empty);
            if (formulas.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "没有可插入的 LaTeX");
            }
            List<FormulaBlock> blocks = _session.ToMathMl(formulas);
            InsertBlocks(blocks, "自动化插入公式");
            return string.Join("\n", formulas.ToArray());
        }

        internal string SyncSelectionToFormula()
        {
            string text = WordIntegration.SelectionText(_addin.Application);
            List<string> formulas = WordIntegration.ExtractFormulas(text);
            if (formulas.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "选区里没有 LaTeX 文本");
            }
            string documentName = WordIntegration.ActiveDocumentName(_addin.Application);
            List<FormulaBlock> blocks = _session.ToMathMl(formulas);
            ReplaceSelectionWithBlocks(blocks, documentName);
            return string.Join("\n", formulas.ToArray());
        }

        internal string SyncSelectionToLatex()
        {
            List<string> omml = WordIntegration.SelectionOmml(_addin.Application);
            if (omml.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "选区里没有 Word 原生公式");
            }
            string documentName = WordIntegration.ActiveDocumentName(_addin.Application);
            var parts = new List<string>();
            foreach (string item in omml)
            {
                parts.Add(_session.FromOmml(item));
            }
            string latex = string.Join(Environment.NewLine + Environment.NewLine, parts.ToArray());
            ReplaceSelectionWithText(latex, documentName);
            return latex;
        }

        internal string SyncInsertLast()
        {
            if (_lastBlocks.Count == 0)
            {
                string draft = _session.LoadDraft(SlotOcr);
                if (string.IsNullOrWhiteSpace(draft))
                {
                    throw new EngineError(Protocol.BadRequest, "没有上次识别结果，识别草稿也是空的");
                }
                List<FormulaBlock> restored = _session.ToMathMl(WordIntegration.ExtractFormulas(draft));
                InsertBlocks(restored, "自动化插入识别草稿");
                return draft.Trim();
            }
            InsertBlocks(_lastBlocks, "自动化插入上次识别结果");
            var latex = new List<string>();
            foreach (FormulaBlock block in _lastBlocks)
            {
                latex.Add(block.Latex);
            }
            return string.Join("\n", latex.ToArray());
        }

        internal string SyncSaveDraft()
        {
            List<string> omml = WordIntegration.SelectionOmml(_addin.Application);
            if (omml.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "选区里没有 Word 原生公式");
            }
            var parts = new List<string>();
            foreach (string item in omml)
            {
                parts.Add(_session.FromOmml(item));
            }
            string text = string.Join(Environment.NewLine + Environment.NewLine, parts.ToArray());
            _session.SaveDraft(SlotEditing, text);
            return text;
        }

        internal string SyncRestoreDraft(string slot)
        {
            string normalized = string.IsNullOrEmpty(slot) ? SlotEditing : slot;
            string text = _session.LoadDraft(normalized);
            if (string.IsNullOrWhiteSpace(text))
            {
                throw new EngineError(Protocol.BadRequest, normalized + " 草稿是空的");
            }
            List<FormulaBlock> blocks = _session.ToMathMl(WordIntegration.ExtractFormulas(text));
            InsertBlocks(blocks, "自动化恢复" + normalized + "草稿");
            return text.Trim();
        }

        internal string SyncExportDocx(string path)
        {
            var formulas = new List<string>();
            foreach (FormulaBlock block in _lastBlocks)
            {
                if (!string.IsNullOrEmpty(block.Latex))
                {
                    formulas.Add(block.Latex);
                }
            }
            if (formulas.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "没有可导出的公式，请先插入或识别一次");
            }
            _session.ExportDocx(formulas, path);
            return formulas.Count + "|" + path;
        }

        internal string SyncDiagnostics()
        {
            return Json.Pretty(_session.Diagnostics());
        }

        internal string SyncRestart()
        {
            Dictionary<string, object> info = _session.Restart();
            UpdateEngineStatus();
            return Json.Str(info, "engine_version");
        }

        #endregion

        #region 基础设施

        private bool CheckDocument()
        {
            string reason;
            if (WordIntegration.CanEdit(_addin.Application, out reason))
            {
                return true;
            }
            Notify(reason);
            return false;
        }

        private bool SameDocument(string documentName)
        {
            if (string.IsNullOrEmpty(documentName))
            {
                return true;
            }
            string current = WordIntegration.ActiveDocumentName(_addin.Application);
            if (string.Equals(current, documentName, StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
            Notify("处理期间切换了文档，已取消插入。请回到原文档重新操作。");
            return false;
        }

        private void Background(string title, Action work)
        {
            Task.Run(delegate
            {
                try
                {
                    work();
                }
                catch (EngineError ex)
                {
                    AddinLog.Error(title + "失败", ex);
                    Post(delegate { ReportFailure(title, ex.DisplayText); });
                }
                catch (Exception ex)
                {
                    AddinLog.Error(title + "失败", ex);
                    Post(delegate { ReportFailure(title, ex.Message); });
                }
                finally
                {
                    Post(ClearBusy);
                }
            });
        }

        private void ReportFailure(string title, string message)
        {
            UpdateEngineStatus();
            SetStatus(title + "失败");
            MessageBox.Show(message, "Formula Studio · " + title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }

        private void Post(Action action)
        {
            if (_disposed)
            {
                return;
            }
            try
            {
                if (_dispatcher != null && _dispatcher.IsHandleCreated)
                {
                    _dispatcher.BeginInvoke(action);
                }
            }
            catch (Exception ex)
            {
                AddinLog.Warn("切回 Word 主线程失败：" + ex.Message);
            }
        }

        private void UpdateEngineStatus()
        {
            Dictionary<string, object> info = _session.EngineInfo;
            if (info == null)
            {
                _status = "引擎：未连接";
            }
            else
            {
                string device = Json.Str(info, "device");
                _status = string.Format(
                    CultureInfo.InvariantCulture, "引擎 {0} · {1} · 模型{2}",
                    Json.Str(info, "engine_version"),
                    string.IsNullOrEmpty(device) ? "cpu" : device.ToUpperInvariant(),
                    Json.Bool(info, "model_ready") ? "就绪" : "缺失");
            }
            Invalidate();
        }

        private void SetBusy(string message)
        {
            _busy = true;
            SetStatus(message);
            Invalidate();
        }

        private void ClearBusy()
        {
            _busy = false;
            Invalidate();
        }

        private void SetStatus(string message)
        {
            try
            {
                _addin.Application.StatusBar = message;
            }
            catch (Exception)
            {
                // Word 正在关闭时状态栏不可用。
            }
        }

        private void Invalidate()
        {
            if (_ribbon != null)
            {
                _ribbon.Invalidate();
            }
        }

        private void Notify(string message)
        {
            MessageBox.Show(message, "Formula Studio", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        #endregion

        public void Dispose()
        {
            if (_disposed)
            {
                return;
            }
            _disposed = true;
            _session.Notification -= OnNotification;
            _session.Dispose();
        }
    }
}
