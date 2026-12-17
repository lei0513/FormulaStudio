using System;
using System.Windows.Forms;
using FormulaStudio.WordAddin.Commands;
using FormulaStudio.WordAddin.Engine;
using Office = Microsoft.Office.Core;

namespace FormulaStudio.WordAddin
{
    public partial class ThisAddIn
    {
        internal AddinController Controller { get; private set; }

        /// <summary>Word 主线程上的隐藏控件，用来把引擎通知切回 UI 线程。</summary>
        internal Control Dispatcher { get; private set; }

        private AddinAutomation _automation;

        private void ThisAddIn_Startup(object sender, EventArgs e)
        {
            try
            {
                AddinLog.Info(string.Format(
                    "加载项启动：Word {0}，进程 {1}，协议 v{2}",
                    WordVersion(), Environment.Is64BitProcess ? "x64" : "x86", Protocol.Version));
                Dispatcher = new Control();
                Dispatcher.CreateControl();
                Controller = new AddinController(this, Dispatcher);
            }
            catch (Exception ex)
            {
                // 跨 COM 边界不能抛异常，否则 Word 会把加载项记入禁用列表。
                AddinLog.Error("加载项启动失败", ex);
            }
        }

        private void ThisAddIn_Shutdown(object sender, EventArgs e)
        {
            try
            {
                if (Controller != null)
                {
                    Controller.Dispose();
                }
                AddinLog.Info("加载项已卸载");
            }
            catch (Exception ex)
            {
                AddinLog.Error("加载项卸载失败", ex);
            }
        }

        internal string WordVersion()
        {
            try { return Application.Version; }
            catch (Exception) { return "未知"; }
        }

        protected override Office.IRibbonExtensibility CreateRibbonExtensibilityObject()
        {
            return new FormulaStudioRibbon(this);
        }

        /// <summary>
        /// 暴露 addin.Object：供 tools/test_addin.py 与高级用户在 Word 外同步驱动同一套命令
        /// （用法见方案 §7 的 tools/test_addin.py）。
        /// </summary>
        protected override object RequestComAddInAutomationService()
        {
            if (_automation == null)
            {
                _automation = new AddinAutomation(this);
            }
            return _automation;
        }

        #region VSTO 生成的代码

        /// <summary>
        /// 设计器支持所需的方法 - 不要修改
        /// 使用代码编辑器修改此方法的内容。
        /// </summary>
        private void InternalStartup()
        {
            this.Startup += new System.EventHandler(ThisAddIn_Startup);
            this.Shutdown += new System.EventHandler(ThisAddIn_Shutdown);
        }

        #endregion
    }
}
