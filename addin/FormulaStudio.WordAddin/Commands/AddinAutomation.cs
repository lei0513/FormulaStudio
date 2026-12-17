using System;
using System.Runtime.InteropServices;

namespace FormulaStudio.WordAddin.Commands
{
    /// <summary>
    /// 通过 VSTO 的 RequestComAddInAutomationService 暴露给 Word 外部调用（addin.Object）。
    /// 用途：无界面地跑插入/互转/草稿/导出用例（tools/test_addin.py），
    /// 以及给高级用户提供脚本化入口。所有方法同步执行，异常统一转成 "ERROR: …" 文本。
    /// </summary>
    [ComVisible(true)]
    [Guid("9C6E2B41-7D2A-4E8C-9A55-3F1D6B8E0A72")]
    [ClassInterface(ClassInterfaceType.AutoDual)]
    public class AddinAutomation
    {
        private readonly ThisAddIn _addin;

        internal AddinAutomation(ThisAddIn addin)
        {
            _addin = addin;
        }

        public string Status
        {
            get
            {
                AddinController controller = Controller;
                return controller == null ? "引擎：未就绪" : controller.StatusLine;
            }
        }

        public bool Busy
        {
            get
            {
                AddinController controller = Controller;
                return controller == null || controller.Busy;
            }
        }

        public string Hello()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncHello(); });
        }

        public string HotkeyStatus()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncHotkeyStatus(); });
        }

        public string InsertLatex(string latex)
        {
            return Guard(delegate(AddinController controller) { return controller.SyncInsertLatex(latex); });
        }

        public string SelectionToFormula()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncSelectionToFormula(); });
        }

        public string SelectionToLatex()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncSelectionToLatex(); });
        }

        public string InsertLast()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncInsertLast(); });
        }

        public string SaveDraft()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncSaveDraft(); });
        }

        public string RestoreDraft(string slot)
        {
            return Guard(delegate(AddinController controller) { return controller.SyncRestoreDraft(slot); });
        }

        public string ExportDocx(string path)
        {
            return Guard(delegate(AddinController controller) { return controller.SyncExportDocx(path); });
        }

        public string Diagnostics()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncDiagnostics(); });
        }

        public string Restart()
        {
            return Guard(delegate(AddinController controller) { return controller.SyncRestart(); });
        }

        private AddinController Controller
        {
            get { return _addin == null ? null : _addin.Controller; }
        }

        private string Guard(Func<AddinController, string> action)
        {
            AddinController controller = Controller;
            if (controller == null)
            {
                return "ERROR: 加载项控制器未就绪";
            }
            try
            {
                return action(controller) ?? string.Empty;
            }
            catch (Engine.EngineError ex)
            {
                Engine.AddinLog.Error("自动化调用失败", ex);
                return "ERROR: " + ex.Code + " " + ex.DisplayText;
            }
            catch (Exception ex)
            {
                Engine.AddinLog.Error("自动化调用失败", ex);
                return "ERROR: " + ex.GetType().Name + " " + ex.Message;
            }
        }
    }
}
