using System;
using System.Globalization;
using System.IO;

namespace FormulaStudio.WordAddin.Engine
{
    /// <summary>加载项日志：%LOCALAPPDATA%\FormulaStudio\logs\addin.log，与引擎日志同目录。</summary>
    internal static class AddinLog
    {
        private const long MaxBytes = 2 * 1024 * 1024;
        private static readonly object Gate = new object();

        internal static string Directory
        {
            get
            {
                return Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "FormulaStudio", "logs");
            }
        }

        internal static string FilePath
        {
            get { return Path.Combine(Directory, "addin.log"); }
        }

        internal static void Info(string message)
        {
            Write("INFO", message, null);
        }

        internal static void Warn(string message)
        {
            Write("WARN", message, null);
        }

        internal static void Error(string message, Exception exception)
        {
            Write("ERROR", message, exception);
        }

        private static void Write(string level, string message, Exception exception)
        {
            try
            {
                lock (Gate)
                {
                    System.IO.Directory.CreateDirectory(Directory);
                    Rotate();
                    string line = string.Format(
                        CultureInfo.InvariantCulture,
                        "{0:yyyy-MM-dd HH:mm:ss.fff} [{1}] {2}{3}{4}",
                        DateTime.Now, level, message,
                        exception == null ? string.Empty : "：" + exception.GetType().Name + " " + exception.Message,
                        Environment.NewLine);
                    File.AppendAllText(FilePath, line, System.Text.Encoding.UTF8);
                }
            }
            catch (Exception)
            {
                // 日志失败不能影响加载项本体。
            }
        }

        private static void Rotate()
        {
            var info = new FileInfo(FilePath);
            if (!info.Exists || info.Length < MaxBytes)
            {
                return;
            }
            string backup = Path.Combine(Directory, "addin.1.log");
            try
            {
                if (File.Exists(backup))
                {
                    File.Delete(backup);
                }
                File.Move(FilePath, backup);
            }
            catch (IOException)
            {
                // 另一个进程正在写入时忽略，下一次再轮转。
            }
        }
    }
}
