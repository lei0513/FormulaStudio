using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using System.Xml.Linq;
using FormulaStudio.WordAddin.Engine;
using WordApi = Microsoft.Office.Interop.Word;

namespace FormulaStudio.WordAddin.WordHost
{
    /// <summary>插入失败；ClipboardPrepared 为 true 时公式已经放进剪贴板，可让用户手动 Ctrl+V。</summary>
    internal sealed class FormulaInsertException : Exception
    {
        internal FormulaInsertException(string message, bool clipboardPrepared)
            : base(message)
        {
            ClipboardPrepared = clipboardPrepared;
        }

        internal bool ClipboardPrepared { get; private set; }
    }

    /// <summary>
    /// Word 文档侧读写：选区文本、选区 OMML、剪贴板插入与撤销合并。
    /// 所有方法都必须在 Word 主线程上调用。
    /// </summary>
    internal static class WordIntegration
    {
        private const string MathNamespace = "http://schemas.openxmlformats.org/officeDocument/2006/math";

        /// <summary>检查当前文档能否写入，返回可读原因而不是抛 COM 异常。</summary>
        internal static bool CanEdit(WordApi.Application application, out string reason)
        {
            reason = string.Empty;
            try
            {
                if (application == null)
                {
                    reason = "Word 尚未就绪，请稍后重试";
                    return false;
                }
                if (application.Documents.Count == 0)
                {
                    reason = "当前没有打开的文档，请先新建或打开一个文档";
                    return false;
                }
                WordApi.Document document = application.ActiveDocument;
                if (document == null)
                {
                    reason = "当前没有活动文档";
                    return false;
                }
                if (document.ReadOnly)
                {
                    reason = "当前文档是只读的（可能来自受保护视图或文件属性），请另存副本后再插入";
                    return false;
                }
                if (document.ProtectionType != WordApi.WdProtectionType.wdNoProtection)
                {
                    reason = "当前文档已启用保护，请先在“审阅→限制编辑”中停止保护";
                    return false;
                }
                if (application.ActiveWindow == null)
                {
                    reason = "当前没有活动窗口";
                    return false;
                }
            }
            catch (COMException ex)
            {
                reason = "无法读取文档状态：" + ex.Message;
                return false;
            }
            return true;
        }

        internal static string ActiveDocumentName(WordApi.Application application)
        {
            try { return application.ActiveDocument.Name; }
            catch (Exception) { return string.Empty; }
        }

        internal static string ActiveDocumentFullName(WordApi.Application application)
        {
            try { return application.ActiveDocument.FullName; }
            catch (Exception) { return string.Empty; }
        }

        /// <summary>选区纯文本；去掉 Word 的段落结束符与单元格标记。</summary>
        internal static string SelectionText(WordApi.Application application)
        {
            string text = application.Selection.Text;
            if (string.IsNullOrEmpty(text))
            {
                return string.Empty;
            }
            return text.Replace("\r", "\n").Replace("\a", string.Empty).Trim();
        }

        /// <summary>
        /// 从选区文本取公式：优先识别 $...$、$$...$$、\(...\)、\[...\]；
        /// 一段都没匹配到时，按“整段就是裸 LaTeX”处理。
        /// </summary>
        internal static List<string> ExtractFormulas(string text)
        {
            var formulas = new List<string>();
            if (string.IsNullOrWhiteSpace(text))
            {
                return formulas;
            }
            int index = 0;
            while (index < text.Length)
            {
                int start;
                string terminator;
                if (!TryFindDelimiter(text, index, out start, out terminator))
                {
                    break;
                }
                int bodyStart = start + terminator.Length;
                int end = text.IndexOf(terminator, bodyStart, StringComparison.Ordinal);
                if (end <= bodyStart)
                {
                    break;
                }
                string body = text.Substring(bodyStart, end - bodyStart).Trim();
                if (body.Length > 0)
                {
                    formulas.Add(body);
                }
                index = end + terminator.Length;
            }
            if (formulas.Count == 0)
            {
                return SplitBareFormulas(text);
            }
            return formulas;
        }

        /// <summary>
        /// 没有 $…$ 之类定界符时，按顶层空行把裸 LaTeX 拆成多条公式；
        /// 用 \begin…\end 环境与花括号深度保持跨行结构不被切断。
        /// </summary>
        private static List<string> SplitBareFormulas(string text)
        {
            var formulas = new List<string>();
            var lines = new List<string>();
            int braces = 0;
            int depth = 0;

            foreach (string line in text.Replace("\r\n", "\n").Split('\n'))
            {
                if (string.IsNullOrWhiteSpace(line) && lines.Count == 0)
                {
                    continue;
                }
                lines.Add(line);
                foreach (Match match in TokenRegex.Matches(line))
                {
                    string token = match.Value;
                    if (token.StartsWith("\\begin{", StringComparison.Ordinal))
                    {
                        depth++;
                    }
                    else if (token.StartsWith("\\end{", StringComparison.Ordinal))
                    {
                        depth--;
                    }
                    else if (token == "{")
                    {
                        braces++;
                    }
                    else if (token == "}")
                    {
                        braces--;
                    }
                }
                if ((depth == 0 && braces == 0) || depth < 0 || braces < 0)
                {
                    string block = string.Join("\n", lines.ToArray()).Trim();
                    if (block.Length > 0)
                    {
                        formulas.Add(block);
                    }
                    lines.Clear();
                    depth = 0;
                    braces = 0;
                }
            }
            if (lines.Count > 0)
            {
                string block = string.Join("\n", lines.ToArray()).Trim();
                if (block.Length > 0)
                {
                    formulas.Add(block);
                }
            }
            return formulas;
        }

        private static readonly Regex TokenRegex = new Regex(
            @"\\(?:begin|end)\{[^{}]+\}|\\[A-Za-z]+|\\[\s\S]|[{}]",
            RegexOptions.Compiled);

        private static bool TryFindDelimiter(string text, int from, out int start, out string terminator)
        {
            start = -1;
            terminator = string.Empty;
            for (int position = from; position < text.Length; position++)
            {
                if (text[position] != '$' && text[position] != '\\')
                {
                    continue;
                }
                if (string.CompareOrdinal(text, position, "$$", 0, 2) == 0)
                {
                    start = position;
                    terminator = "$$";
                    return true;
                }
                if (string.CompareOrdinal(text, position, "\\[", 0, 2) == 0)
                {
                    start = position;
                    terminator = "\\]";
                    return true;
                }
                if (string.CompareOrdinal(text, position, "\\(", 0, 2) == 0)
                {
                    start = position;
                    terminator = "\\)";
                    return true;
                }
                if (text[position] == '$')
                {
                    start = position;
                    terminator = "$";
                    return true;
                }
            }
            return false;
        }

        /// <summary>选区里的 Word 原生公式（OMML 片段），按出现顺序返回。</summary>
        internal static List<string> SelectionOmml(WordApi.Application application)
        {
            var formulas = new List<string>();
            string xml;
            try
            {
                xml = application.Selection.WordOpenXML;
            }
            catch (COMException ex)
            {
                throw new FormulaInsertException("无法读取选区 XML：" + ex.Message, false);
            }
            if (string.IsNullOrEmpty(xml))
            {
                return formulas;
            }
            XDocument document;
            try
            {
                document = XDocument.Parse(xml);
            }
            catch (Exception ex)
            {
                throw new FormulaInsertException("选区 XML 解析失败：" + ex.Message, false);
            }
            XNamespace math = MathNamespace;
            foreach (XElement element in document.Descendants(math + "oMath"))
            {
                formulas.Add(element.ToString(SaveOptions.DisableFormatting));
            }
            return formulas;
        }

        internal static void InsertBlocks(
            WordApi.Application application, IList<FormulaBlock> blocks, string undoLabel)
        {
            RunUndo(application, undoLabel, delegate
            {
                PasteBlocks(application, blocks);
            });
        }

        /// <summary>替换选区：先删除原文，再插入公式，整体合成一次撤销。</summary>
        internal static void ReplaceSelectionWithBlocks(
            WordApi.Application application, IList<FormulaBlock> blocks, string undoLabel)
        {
            RunUndo(application, undoLabel, delegate
            {
                application.Selection.Delete();
                PasteBlocks(application, blocks);
            });
        }

        internal static void ReplaceSelectionWithText(
            WordApi.Application application, string text, string undoLabel)
        {
            RunUndo(application, undoLabel, delegate
            {
                WordApi.Selection selection = application.Selection;
                selection.Delete();
                if (!string.IsNullOrEmpty(text))
                {
                    selection.TypeText(text);
                }
            });
        }

        private static void PasteBlocks(WordApi.Application application, IList<FormulaBlock> blocks)
        {
            if (blocks == null || blocks.Count == 0)
            {
                throw new FormulaInsertException("没有可插入的公式", false);
            }
            WordApi.Selection selection = application.Selection;
            for (int index = 0; index < blocks.Count; index++)
            {
                // 多行结果逐条插入、每条一段：避免把 mtable 一次性粘成“公式阵列”。
                if (index > 0)
                {
                    selection.TypeParagraph();
                }
                PasteOne(selection, blocks[index]);
            }
        }

        private static void PasteOne(WordApi.Selection selection, FormulaBlock block)
        {
            ClipboardGuard guard = ClipboardGuard.Capture();
            try
            {
                PlaceOnClipboard(block);
                selection.Paste();
            }
            catch (FormulaInsertException)
            {
                guard.Keep();
                throw;
            }
            catch (Exception ex)
            {
                guard.Keep();
                throw new FormulaInsertException("粘贴公式失败：" + ex.Message, true);
            }
            finally
            {
                guard.Dispose();
            }
        }

        private static void PlaceOnClipboard(FormulaBlock block)
        {
            List<ClipboardEntry> entries = FormulaPayload.Build(block);
            NativeClipboard.Set(entries);
        }

        private static void RunUndo(WordApi.Application application, string label, Action action)
        {
            WordApi.UndoRecord record = null;
            try
            {
                record = application.UndoRecord;
                if (record != null)
                {
                    record.StartCustomRecord(label);
                }
            }
            catch (Exception ex)
            {
                AddinLog.Warn("开始自定义撤销失败：" + ex.Message);
                record = null;
            }
            try
            {
                action();
            }
            finally
            {
                if (record != null)
                {
                    try { record.EndCustomRecord(); }
                    catch (Exception ex) { AddinLog.Warn("结束自定义撤销失败：" + ex.Message); }
                }
            }
        }
    }
}
