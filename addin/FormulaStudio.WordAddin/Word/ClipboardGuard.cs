using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using FormulaStudio.WordAddin.Engine;

namespace FormulaStudio.WordAddin.WordHost
{
    /// <summary>一条要写入剪贴板的数据：命名格式经 RegisterClipboardFormat 得到 id，预定义格式直接用常量 id。</summary>
    internal sealed class ClipboardEntry
    {
        internal ClipboardEntry(uint format, byte[] data)
        {
            Format = format;
            Data = data;
        }

        internal uint Format { get; private set; }

        internal byte[] Data { get; private set; }
    }

    /// <summary>
    /// 公式插入载荷：与 app/clipboard.py 的 mathml_mime 保持同一套剪贴板约定——
    /// 注册格式 MathML（UTF-8 + NUL）、MathML Presentation，Office Math RTF，纯文本用 MathML 源码兜底，
    /// 明确不提供 HTML，避免 Word 2013 优先选中 HTML 后粘出空公式。
    /// </summary>
    internal static class FormulaPayload
    {
        internal static List<ClipboardEntry> Build(FormulaBlock block)
        {
            var entries = new List<ClipboardEntry>();
            if (!string.IsNullOrEmpty(block.MathML))
            {
                byte[] mathml = Encoding.UTF8.GetBytes(block.MathML + "\0");
                entries.Add(new ClipboardEntry(NativeClipboard.Register("MathML"), mathml));
                entries.Add(new ClipboardEntry(NativeClipboard.Register("MathML Presentation"), mathml));
                // 纯文本兜底：与 mathml_mime 一致，用 MathML 源码而不是 LaTeX。
                byte[] text = Encoding.Unicode.GetBytes(block.MathML + "\0");
                entries.Add(new ClipboardEntry(NativeClipboard.CF_UNICODETEXT, text));
            }
            else if (!string.IsNullOrEmpty(block.Latex))
            {
                byte[] text = Encoding.Unicode.GetBytes(block.Latex + "\0");
                entries.Add(new ClipboardEntry(NativeClipboard.CF_UNICODETEXT, text));
            }
            if (!string.IsNullOrEmpty(block.RtfBase64))
            {
                try
                {
                    byte[] rtf = Convert.FromBase64String(block.RtfBase64);
                    byte[] terminated = new byte[rtf.Length + 1];
                    Buffer.BlockCopy(rtf, 0, terminated, 0, rtf.Length);
                    terminated[rtf.Length] = 0;
                    entries.Add(new ClipboardEntry(NativeClipboard.Register("Rich Text Format"), terminated));
                }
                catch (FormatException ex)
                {
                    AddinLog.Warn("RTF 载荷解码失败：" + ex.Message);
                }
            }
            return entries;
        }
    }

    /// <summary>
    /// 直接用 Win32 剪贴板 API 写数据：绕过 .NET Clipboard 对 STA 线程的要求，
    /// 也避免 DataObject 对自定义格式用 IStream 落地导致 Word 跨进程读不到。
    /// 字节序列与 app/clipboard.py 一致——MathML 用 UTF-8 + NUL，RTF 用 ASCII + NUL。
    /// </summary>
    internal static class NativeClipboard
    {
        internal const uint CF_UNICODETEXT = 13;

        private const uint GMEM_MOVEABLE = 0x0002;

        [DllImport("user32.dll", SetLastError = true)]
        private static extern uint RegisterClipboardFormat(string format);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool OpenClipboard(IntPtr hWndNewOwner);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool EmptyClipboard();

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr SetClipboardData(uint format, IntPtr hMem);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool CloseClipboard();

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr GlobalAlloc(uint flags, UIntPtr bytes);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr GlobalLock(IntPtr hMem);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GlobalUnlock(IntPtr hMem);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr GlobalFree(IntPtr hMem);

        internal static uint Register(string name)
        {
            uint id = RegisterClipboardFormat(name);
            if (id == 0)
            {
                throw new FormulaInsertException("注册剪贴板格式失败：" + name, false);
            }
            return id;
        }

        internal static void Set(IList<ClipboardEntry> entries)
        {
            for (int attempt = 0; attempt < 3; attempt++)
            {
                if (TrySet(entries))
                {
                    return;
                }
                Thread.Sleep(80);
            }
            throw new FormulaInsertException("剪贴板被其他程序占用", false);
        }

        private static bool TrySet(IList<ClipboardEntry> entries)
        {
            if (!OpenClipboard(IntPtr.Zero))
            {
                return false;
            }
            try
            {
                EmptyClipboard();
                foreach (ClipboardEntry entry in entries)
                {
                    Put(entry.Format, entry.Data);
                }
                return true;
            }
            finally
            {
                CloseClipboard();
            }
        }

        private static void Put(uint format, byte[] data)
        {
            IntPtr memory = GlobalAlloc(GMEM_MOVEABLE, (UIntPtr)(uint)data.Length);
            if (memory == IntPtr.Zero)
            {
                return;
            }
            IntPtr target = GlobalLock(memory);
            if (target == IntPtr.Zero)
            {
                GlobalFree(memory);
                return;
            }
            try
            {
                Marshal.Copy(data, 0, target, data.Length);
            }
            finally
            {
                GlobalUnlock(memory);
            }
            SetClipboardData(format, memory);
        }
    }

    /// <summary>
    /// 粘贴前后的剪贴板快照。恢复是尽力而为：失败的格式只记日志，不阻塞公式插入。
    /// </summary>
    internal sealed class ClipboardGuard : IDisposable
    {
        private readonly IDataObject _snapshot;
        private bool _finished;

        private ClipboardGuard(IDataObject snapshot)
        {
            _snapshot = snapshot;
        }

        internal static ClipboardGuard Capture()
        {
            try
            {
                return new ClipboardGuard(Clipboard.GetDataObject());
            }
            catch (Exception ex)
            {
                AddinLog.Warn("读取剪贴板快照失败：" + ex.Message);
                return new ClipboardGuard(null);
            }
        }

        /// <summary>保留当前剪贴板内容（退化路径：让用户手动 Ctrl+V）。</summary>
        internal void Keep()
        {
            _finished = true;
        }

        public void Dispose()
        {
            if (_finished)
            {
                return;
            }
            _finished = true;
            if (_snapshot == null)
            {
                return;
            }
            for (int attempt = 0; attempt < 5; attempt++)
            {
                try
                {
                    Clipboard.SetDataObject(_snapshot, true);
                    return;
                }
                catch (ExternalException)
                {
                    Thread.Sleep(80);
                }
                catch (Exception ex)
                {
                    AddinLog.Warn("恢复剪贴板失败：" + ex.Message);
                    return;
                }
            }
            AddinLog.Warn("恢复剪贴板失败：剪贴板被其他程序占用");
        }
    }
}
