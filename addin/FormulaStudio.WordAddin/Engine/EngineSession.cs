using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Pipes;
using System.Reflection;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Win32;

namespace FormulaStudio.WordAddin.Engine
{
    /// <summary>连接类错误：可以安全地重连或重启引擎后重试。</summary>
    internal sealed class EngineConnectionError : EngineError
    {
        internal EngineConnectionError(string message, string detail = "")
            : base(Protocol.EngineNotReady, message, detail)
        {
        }
    }

    /// <summary>
    /// 引擎客户端：命名管道连接、hello 握手、超时、静默重连/重启，以及全部方法调用。
    /// 所有方法沿用 app/service/dispatch.py 的方法表，加载项不复刻任何 LaTeX/OMML 逻辑。
    /// </summary>
    internal sealed class EngineSession : IDisposable
    {
        private const int MaxRestartsPerWindow = 2;
        private static readonly TimeSpan RestartWindow = TimeSpan.FromMinutes(5);
        private const string AddinRegistryPath = @"Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin";

        private readonly string _pipePath;
        private readonly string _pipeShortName;
        private readonly string _wordVersion;
        private readonly string _locale;
        private readonly string _addinVersion;
        private readonly object _writeGate = new object();
        private readonly object _pendingGate = new object();
        private readonly Dictionary<string, TaskCompletionSource<Dictionary<string, object>>> _pending =
            new Dictionary<string, TaskCompletionSource<Dictionary<string, object>>>();
        private readonly Queue<DateTime> _restarts = new Queue<DateTime>();

        private NamedPipeClientStream _pipe;
        private Thread _reader;
        private Process _process;
        private Dictionary<string, object> _info;
        private volatile bool _connected;
        private bool _disposed;

        internal EngineSession(string wordVersion, string locale)
        {
            _wordVersion = wordVersion ?? string.Empty;
            _locale = locale ?? CultureInfo.CurrentUICulture.Name;
            _addinVersion = Assembly.GetExecutingAssembly().GetName().Version.ToString();
            _pipePath = DefaultPipePath();
            _pipeShortName = _pipePath.Substring(@"\\.\pipe\".Length);
        }

        /// <summary>引擎通知（无 id 的消息），在读取线程上触发；调用方负责切回 Word 主线程。</summary>
        internal event Action<Dictionary<string, object>> Notification;

        internal bool Connected
        {
            get { return _connected; }
        }

        internal string PipePath
        {
            get { return _pipePath; }
        }

        internal Dictionary<string, object> EngineInfo
        {
            get { return _info; }
        }

        /// <summary>最近一次 ocr.recognize 的提示信息（模型降级、跳过的区域等）。</summary>
        internal List<string> LastNotices { get; private set; }

        private static string DefaultPipePath()
        {
            string sid;
            try
            {
                using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
                {
                    sid = identity.User == null ? Environment.UserName : identity.User.Value;
                }
            }
            catch (Exception)
            {
                sid = Environment.UserName;
            }
            return Protocol.PipePrefix + sid + Protocol.PipeSuffix;
        }

        /// <summary>
        /// 保证已连接并完成 hello 握手。首次调用会按需拉起引擎（惰性启动，不在 Word 启动时预载）。
        /// </summary>
        internal Dictionary<string, object> EnsureReady()
        {
            if (!_connected)
            {
                EnsureConnected();
            }
            if (_info == null)
            {
                _info = Hello();
            }
            return _info;
        }

        internal void EnsureConnected()
        {
            if (_connected)
            {
                return;
            }
            if (TryOpen(Protocol.ConnectTimeout))
            {
                return;
            }
            LaunchEngine();
        }

        private void LaunchEngine()
        {
            string executable = LocateExecutable();
            if (executable == null)
            {
                throw new EngineNotReadyError(
                    "找不到 FormulaStudio.exe，请重新运行 Formula Studio 安装程序");
            }
            // §3.1：带上 --parent-pid，Word 退出或崩溃后引擎在 5 秒内自行退出。
            string arguments = string.Format(
                CultureInfo.InvariantCulture,
                "--engine --pipe \"{0}\" --parent-pid {1}",
                _pipePath, Process.GetCurrentProcess().Id);
            AddinLog.Info("启动引擎：" + executable);
            try
            {
                _process = Process.Start(new ProcessStartInfo(executable, arguments)
                {
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WorkingDirectory = Path.GetDirectoryName(executable),
                });
            }
            catch (Exception ex)
            {
                throw new EngineNotReadyError("启动引擎失败：" + ex.Message, ex.ToString());
            }

            DateTime deadline = DateTime.UtcNow.AddMilliseconds(Protocol.LaunchTimeout);
            while (DateTime.UtcNow < deadline)
            {
                if (TryOpen(300))
                {
                    AddinLog.Info("引擎已就绪");
                    return;
                }
                Thread.Sleep(150);
            }
            throw new EngineNotReadyError(string.Format(
                CultureInfo.InvariantCulture,
                "引擎启动超时（{0} 秒），可在诊断中查看日志", Protocol.LaunchTimeout / 1000));
        }

        /// <summary>
        /// 定位引擎可执行文件：安装布局是 {app}\FormulaStudio.exe（加载项在 {app}\Addin\）；
        /// 开发布局则从加载项目录逐级向上找 FormulaStudio.exe 或 dist\FormulaStudio\FormulaStudio.exe。
        /// 也支持用环境变量 FORMULA_STUDIO_ENGINE 显式指定，便于多份构建并存时排查。
        /// </summary>
        internal static string LocateExecutable()
        {
            string overridePath = Environment.GetEnvironmentVariable("FORMULA_STUDIO_ENGINE");
            if (!string.IsNullOrEmpty(overridePath) && File.Exists(overridePath))
            {
                return overridePath;
            }
            return LocateNearResolvedDirectories();
        }

        /// <summary>
        /// 定位桌面版 GUI 可执行文件（不理会 FORMULA_STUDIO_ENGINE，那是指向引擎的测试覆盖）。
        /// 用于“插入公式”打开编辑器。
        /// </summary>
        internal static string LocateDesktopApp()
        {
            return LocateNearResolvedDirectories();
        }

        private static string LocateNearResolvedDirectories()
        {
            foreach (string baseDirectory in ResolveBaseDirectories())
            {
                string found = FindExecutableNear(baseDirectory);
                if (found != null)
                {
                    return found;
                }
            }
            return null;
        }

        /// <summary>
        /// 加载项程序集会被 .NET 影子复制到 %LOCALAPPDATA%\assembly\dl3\...，
        /// Assembly.Location 指向影子副本而非真实安装目录，所以优先从注册表取真实目录。
        /// </summary>
        private static IEnumerable<string> ResolveBaseDirectories()
        {
            string registryDirectory = AddinDirectoryFromRegistry();
            if (!string.IsNullOrEmpty(registryDirectory))
            {
                yield return registryDirectory;
            }
            string assemblyDirectory = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            if (!string.IsNullOrEmpty(assemblyDirectory))
            {
                yield return assemblyDirectory;
            }
        }

        private static string AddinDirectoryFromRegistry()
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(AddinRegistryPath))
                {
                    if (key == null)
                    {
                        return null;
                    }
                    string manifest = key.GetValue("Manifest") as string;
                    if (string.IsNullOrEmpty(manifest))
                    {
                        return null;
                    }
                    int pipe = manifest.IndexOf('|');
                    if (pipe >= 0)
                    {
                        manifest = manifest.Substring(0, pipe);
                    }
                    const string prefix = "file:///";
                    string path = manifest.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)
                        ? manifest.Substring(prefix.Length)
                        : manifest;
                    path = path.Replace('/', '\\');
                    return string.IsNullOrEmpty(path) ? null : Path.GetDirectoryName(path);
                }
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static string FindExecutableNear(string baseDirectory)
        {
            var directory = new DirectoryInfo(baseDirectory);
            for (int level = 0; level < 5 && directory != null; level++)
            {
                string candidate = Path.Combine(directory.FullName, "FormulaStudio.exe");
                if (File.Exists(candidate))
                {
                    return candidate;
                }
                candidate = Path.Combine(directory.FullName, "dist", "FormulaStudio", "FormulaStudio.exe");
                if (File.Exists(candidate))
                {
                    return candidate;
                }
                directory = directory.Parent;
            }
            return null;
        }

        private bool TryOpen(int timeoutMs)
        {
            ClosePipe();
            var pipe = new NamedPipeClientStream(
                ".", _pipeShortName, PipeDirection.InOut,
                PipeOptions.Asynchronous, TokenImpersonationLevel.Identification);
            try
            {
                pipe.Connect(timeoutMs);
            }
            catch (Exception)
            {
                pipe.Dispose();
                return false;
            }
            _pipe = pipe;
            _connected = true;
            _reader = new Thread(ReadLoop) { IsBackground = true, Name = "formula-studio-pipe" };
            _reader.Start();
            return true;
        }

        private void ReadLoop()
        {
            while (!_disposed)
            {
                byte[] payload;
                try
                {
                    payload = Frames.Read(_pipe);
                }
                catch (Exception ex)
                {
                    if (!_disposed)
                    {
                        AddinLog.Warn("读取引擎消息失败：" + ex.GetType().Name + " " + ex.Message);
                    }
                    break;
                }
                if (payload == null)
                {
                    break;
                }

                Dictionary<string, object> message;
                try
                {
                    message = Frames.Decode(payload);
                }
                catch (Exception ex)
                {
                    AddinLog.Warn("引擎消息解码失败：" + ex.Message);
                    break;
                }

                if (message.ContainsKey("id") && (message.ContainsKey("ok") || message.ContainsKey("error")))
                {
                    Complete(message);
                    continue;
                }

                Action<Dictionary<string, object>> handler = Notification;
                if (handler == null)
                {
                    continue;
                }
                try
                {
                    handler(message);
                }
                catch (Exception ex)
                {
                    AddinLog.Error("处理引擎通知失败", ex);
                }
            }
            MarkDisconnected("引擎连接已断开");
        }

        private void Complete(Dictionary<string, object> message)
        {
            string id = Json.Str(message, "id");
            TaskCompletionSource<Dictionary<string, object>> slot = null;
            lock (_pendingGate)
            {
                if (_pending.TryGetValue(id, out slot))
                {
                    _pending.Remove(id);
                }
            }
            if (slot == null)
            {
                return;
            }
            if (Json.Bool(message, "ok"))
            {
                slot.TrySetResult(Json.Dict(message, "result") ?? new Dictionary<string, object>());
                return;
            }
            Dictionary<string, object> error = Json.Dict(message, "error") ?? new Dictionary<string, object>();
            slot.TrySetException(new EngineError(
                Json.Str(error, "code"), Json.Str(error, "message"), Json.Str(error, "detail")));
        }

        private void MarkDisconnected(string reason)
        {
            bool wasConnected = _connected;
            _connected = false;
            _info = null;
            if (!wasConnected)
            {
                return;
            }
            AddinLog.Warn(reason);
            List<TaskCompletionSource<Dictionary<string, object>>> waiting;
            lock (_pendingGate)
            {
                waiting = new List<TaskCompletionSource<Dictionary<string, object>>>(_pending.Values);
                _pending.Clear();
            }
            foreach (TaskCompletionSource<Dictionary<string, object>> slot in waiting)
            {
                slot.TrySetException(new EngineConnectionError(reason));
            }
        }

        private void ClosePipe()
        {
            NamedPipeClientStream pipe = _pipe;
            _pipe = null;
            _connected = false;
            if (pipe == null)
            {
                return;
            }
            try { pipe.Dispose(); }
            catch (Exception) { }
        }

        /// <summary>带一次重连/重启的请求：只在连接类错误上重试，业务错误原样抛出。</summary>
        internal Dictionary<string, object> Request(
            string method, Dictionary<string, object> parameters, int timeoutMs)
        {
            if (!_connected)
            {
                EnsureConnected();
            }
            try
            {
                return Send(method, parameters, timeoutMs);
            }
            catch (EngineConnectionError)
            {
                if (!AllowRestart())
                {
                    throw;
                }
                AddinLog.Warn("引擎连接异常，重连：" + method);
                Recover();
                return Send(method, parameters, timeoutMs);
            }
        }

        private bool AllowRestart()
        {
            DateTime now = DateTime.UtcNow;
            while (_restarts.Count > 0 && now - _restarts.Peek() > RestartWindow)
            {
                _restarts.Dequeue();
            }
            if (_restarts.Count >= MaxRestartsPerWindow)
            {
                return false;
            }
            _restarts.Enqueue(now);
            return true;
        }

        private void Recover()
        {
            ClosePipe();
            if (TryOpen(Protocol.ConnectTimeout))
            {
                return;
            }
            LaunchEngine();
        }

        private Dictionary<string, object> Send(
            string method, Dictionary<string, object> parameters, int timeoutMs)
        {
            if (!_connected || _pipe == null)
            {
                throw new EngineConnectionError("引擎未连接");
            }
            string id = Guid.NewGuid().ToString("N");
            var slot = new TaskCompletionSource<Dictionary<string, object>>();
            lock (_pendingGate)
            {
                _pending[id] = slot;
            }
            var message = new Dictionary<string, object>
            {
                { "id", id },
                { "method", method },
                { "params", parameters ?? new Dictionary<string, object>() },
            };
            try
            {
                lock (_writeGate)
                {
                    Frames.Write(_pipe, Frames.Encode(message));
                }
            }
            catch (Exception ex)
            {
                lock (_pendingGate)
                {
                    _pending.Remove(id);
                }
                MarkDisconnected("向引擎发送请求失败：" + ex.Message);
                throw new EngineConnectionError("向引擎发送请求失败：" + ex.Message);
            }

            bool completed;
            try
            {
                completed = slot.Task.Wait(timeoutMs);
            }
            catch (AggregateException aggregate)
            {
                Exception inner = aggregate.InnerException;
                if (inner != null)
                {
                    throw inner;
                }
                throw;
            }
            if (!completed)
            {
                lock (_pendingGate)
                {
                    _pending.Remove(id);
                }
                throw new EngineError(
                    Protocol.Busy,
                    string.Format(CultureInfo.InvariantCulture,
                        "等待引擎响应超时（{0}，{1} 秒）", method, timeoutMs / 1000));
            }
            return slot.Task.Result;
        }

        private Dictionary<string, object> Hello()
        {
            var word = new Dictionary<string, object>
            {
                { "version", _wordVersion },
                { "bitness", Environment.Is64BitProcess ? "x64" : "x86" },
                { "locale", CultureInfo.CurrentUICulture.Name },
            };
            var parameters = new Dictionary<string, object>
            {
                { "protocol", Protocol.Version },
                { "addin_version", _addinVersion },
                { "locale", _locale },
                { "word", word },
            };
            Dictionary<string, object> result = Request("hello", parameters, Protocol.HelloTimeout);
            int engineProtocol = Json.Int(result, "protocol", 0);
            if (engineProtocol != Protocol.Version)
            {
                throw new EngineNotReadyError(string.Format(
                    CultureInfo.InvariantCulture,
                    "引擎协议版本不匹配（引擎 {0}，加载项 {1}），请重新运行安装程序",
                    engineProtocol, Protocol.Version));
            }
            _info = result;
            AddinLog.Info(string.Format(
                CultureInfo.InvariantCulture,
                "握手完成：引擎 {0}，模型 {1}，设备 {2}",
                Json.Str(result, "engine_version"),
                Json.Bool(result, "model_ready") ? "就绪" : "缺失",
                Json.Str(result, "device")));
            return result;
        }

        internal List<FormulaBlock> ToMathMl(IList<string> formulas)
        {
            if (formulas == null || formulas.Count == 0)
            {
                throw new EngineError(Protocol.BadRequest, "没有需要转换的公式");
            }
            var parameters = new Dictionary<string, object>
            {
                { "formulas", new List<string>(formulas) },
            };
            Dictionary<string, object> result = Request("convert.to_mathml", parameters, Protocol.ConvertTimeout);
            var blocks = new List<FormulaBlock>();
            foreach (object item in Json.List(result, "blocks"))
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
            return blocks;
        }

        internal string FromOmml(string omml)
        {
            var parameters = new Dictionary<string, object> { { "omml", omml } };
            Dictionary<string, object> result = Request("convert.from_omml", parameters, Protocol.ConvertTimeout);
            return Json.Str(result, "latex");
        }

        internal List<string> Recognize(string imagePath, bool multi)
        {
            var parameters = new Dictionary<string, object>
            {
                { "image_path", imagePath },
                { "multi", multi },
            };
            Dictionary<string, object> result = Request("ocr.recognize", parameters, Protocol.OcrTimeout);
            LastNotices = Json.Strings(result, "notices");
            var formulas = new List<string>();
            foreach (object item in Json.List(result, "blocks"))
            {
                var block = item as Dictionary<string, object>;
                if (block == null)
                {
                    continue;
                }
                string latex = Json.Str(block, "latex");
                if (!string.IsNullOrWhiteSpace(latex))
                {
                    formulas.Add(latex);
                }
            }
            return formulas;
        }

        internal void ExportDocx(IList<string> formulas, string path)
        {
            var parameters = new Dictionary<string, object>
            {
                { "formulas", new List<string>(formulas) },
                { "path", path },
            };
            Request("export.docx", parameters, Protocol.ExportTimeout);
        }

        internal string LoadDraft(string slot)
        {
            var parameters = new Dictionary<string, object> { { "slot", slot } };
            return Json.Str(Request("draft.load", parameters, Protocol.ShortTimeout), "text");
        }

        internal void SaveDraft(string slot, string text)
        {
            var parameters = new Dictionary<string, object>
            {
                { "slot", slot },
                { "text", text ?? string.Empty },
            };
            Request("draft.save", parameters, Protocol.ShortTimeout);
        }

        internal void ClearDraft(string slot)
        {
            var parameters = new Dictionary<string, object> { { "slot", slot } };
            Request("draft.clear", parameters, Protocol.ShortTimeout);
        }

        internal Dictionary<string, object> Settings()
        {
            return Request("settings.get", null, Protocol.ShortTimeout);
        }

        internal Dictionary<string, object> Diagnostics()
        {
            return Request("diagnostics.get", null, Protocol.ShortTimeout);
        }

        internal Dictionary<string, object> HotkeyStatus()
        {
            return Request("hotkey.status", null, Protocol.ShortTimeout);
        }

        /// <summary>触发引擎弹出屏幕截图框，识别结果经 ocr.result 通知回传。</summary>
        internal void TriggerScreenshotCapture(string document)
        {
            var parameters = new Dictionary<string, object> { { "document", document } };
            Request("screenshot.capture", parameters, Protocol.ShortTimeout);
        }

        internal void Shutdown()
        {
            if (!_connected)
            {
                return;
            }
            try
            {
                Request("engine.shutdown", null, Protocol.ShortTimeout);
            }
            catch (EngineError ex)
            {
                AddinLog.Warn("请求引擎退出失败：" + ex.Message);
            }
            finally
            {
                ClosePipe();
                _info = null;
            }
        }

        /// <summary>Ribbon“重启引擎”：结束当前引擎实例并重新建立会话。</summary>
        internal Dictionary<string, object> Restart()
        {
            Shutdown();
            if (_process != null)
            {
                try
                {
                    if (!_process.WaitForExit(5000))
                    {
                        _process.Kill();
                    }
                }
                catch (Exception ex)
                {
                    AddinLog.Warn("结束引擎进程失败：" + ex.Message);
                }
                _process = null;
            }
            _info = null;
            EnsureConnected();
            return Hello();
        }

        public void Dispose()
        {
            if (_disposed)
            {
                return;
            }
            _disposed = true;
            ClosePipe();
            if (_reader != null && _reader.IsAlive)
            {
                _reader.Join(500);
            }
            // 不主动结束引擎：--parent-pid 看门线程会在 Word 退出后回收它。
        }
    }
}
