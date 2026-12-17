using System;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using FormulaStudio.WordAddin.Commands;
using FormulaStudio.WordAddin.Engine;
using Office = Microsoft.Office.Core;

namespace FormulaStudio.WordAddin
{
    /// <summary>
    /// XML Ribbon：选项卡“公式”下五组入口，全部转发给 AddinController。
    /// 回调必须 public 才能被 Word 通过 IDispatch 调用，且不能把异常抛回 COM 边界。
    /// </summary>
    [ComVisible(true)]
    public class FormulaStudioRibbon : Office.IRibbonExtensibility
    {
        private const string ResourceName = "FormulaStudio.WordAddin.Ribbon.FormulaStudioRibbon.xml";
        private const string IconPrefix = "FormulaStudio.WordAddin.Ribbon.Icons.";
        private static string _customUi;

        private readonly ThisAddIn _addin;
        private Office.IRibbonUI _ui;

        internal FormulaStudioRibbon(ThisAddIn addin)
        {
            _addin = addin;
        }

        public string GetCustomUI(string ribbonID)
        {
            try
            {
                if (_customUi != null)
                {
                    return _customUi;
                }
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName))
                {
                    if (stream == null)
                    {
                        AddinLog.Error("找不到 Ribbon 资源：" + ResourceName, null);
                        return string.Empty;
                    }
                    using (var reader = new StreamReader(stream))
                    {
                        _customUi = reader.ReadToEnd();
                    }
                }
                return _customUi;
            }
            catch (Exception ex)
            {
                AddinLog.Error("读取 Ribbon 定义失败", ex);
                return string.Empty;
            }
        }

        public void OnRibbonLoad(Office.IRibbonUI ribbonUI)
        {
            _ui = ribbonUI;
            try
            {
                if (_addin.Controller != null)
                {
                    _addin.Controller.AttachRibbon(this);
                }
            }
            catch (Exception ex)
            {
                AddinLog.Error("Ribbon 初始化失败", ex);
            }
        }

        public void OnScreenshot(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ScreenshotRecognize(); });
        }

        public void OnPasteImage(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.PasteImageRecognize(); });
        }

        public void OnOpenImage(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.OpenImageRecognize(); });
        }

        public void OnInsertLast(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.InsertLastRecognized(); });
        }

        public void OnInsertFormula(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.InsertFormula(); });
        }

        public object OnGetFormulaImage(Office.IRibbonControl control)
        {
            try
            {
                string filename;
                switch (control.Id)
                {
                    case "FormulaStudio.BtnInsertFormula": filename = "InsertFormula.png"; break;
                    case "FormulaStudio.BtnLatexToFormula": filename = "LatexToFormula.png"; break;
                    case "FormulaStudio.BtnFormulaToLatex": filename = "FormulaToLatex.png"; break;
                    default: return null;
                }
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(IconPrefix + filename))
                using (Image image = Image.FromStream(stream))
                {
                    return RibbonPicture.ToPictureDisp(image);
                }
            }
            catch (Exception ex)
            {
                AddinLog.Error("读取公式命令图标失败", ex);
                return null;
            }
        }

        private sealed class RibbonPicture : AxHost
        {
            private RibbonPicture() : base(string.Empty) { }

            internal static object ToPictureDisp(Image image)
            {
                return GetIPictureDispFromPicture(image);
            }
        }

        public void OnInsertSymbol(Office.IRibbonControl control)
        {
            string latex = control == null ? null : control.Tag;
            Invoke(control, delegate(AddinController controller) { controller.InsertSymbol(latex); });
        }

        public void OnLatexToFormula(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.LatexToFormula(); });
        }

        public void OnFormulaToLatex(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.FormulaToLatex(); });
        }

        public void OnClipboardFormula(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ClipboardFormula(); });
        }

        public void OnExportDocx(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ExportDocx(); });
        }

        public void OnOpenEditor(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.OpenEditor(); });
        }

        public void OnRestoreEditingDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.RestoreEditingDraft(); });
        }

        public void OnRestoreOcrDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.RestoreOcrDraft(); });
        }

        public void OnSaveDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.SaveDraft(); });
        }

        public void OnClearEditingDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ClearEditingDraft(); });
        }

        public void OnClearOcrDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ClearOcrDraft(); });
        }

        public void OnClearPreviousDraft(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ClearPreviousDraft(); });
        }

        public void OnEngineStatus(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ShowEngineStatus(); });
        }

        public void OnOpenSettings(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.OpenSettings(); });
        }

        public void OnDiagnostics(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ShowDiagnostics(); });
        }

        public void OnRepair(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.RepairAddin(); });
        }

        public void OnAbout(Office.IRibbonControl control)
        {
            Invoke(control, delegate(AddinController controller) { controller.ShowAbout(); });
        }

        public bool OnGetInsertEnabled(Office.IRibbonControl control)
        {
            AddinController controller = Controller;
            return controller == null || !controller.Busy;
        }

        public string OnGetEngineLabel(Office.IRibbonControl control)
        {
            AddinController controller = Controller;
            return controller == null ? "引擎：未就绪" : controller.StatusLine;
        }

        public string OnGetScreenshotTip(Office.IRibbonControl control)
        {
            return "截图识别由引擎的全局热键完成：按下设置的组合键框选公式，结果直接插入光标处";
        }

        internal void Invalidate()
        {
            try
            {
                if (_ui != null)
                {
                    _ui.Invalidate();
                }
            }
            catch (Exception)
            {
                // Word 关闭过程中 Ribbon 可能已经失效。
            }
        }

        private AddinController Controller
        {
            get { return _addin == null ? null : _addin.Controller; }
        }

        private void Invoke(Office.IRibbonControl control, Action<AddinController> action)
        {
            AddinController controller = Controller;
            if (controller == null)
            {
                return;
            }
            try
            {
                action(controller);
            }
            catch (Exception ex)
            {
                string id = control == null ? "?" : control.Id;
                AddinLog.Error("Ribbon 回调失败：" + id, ex);
            }
        }
    }
}
