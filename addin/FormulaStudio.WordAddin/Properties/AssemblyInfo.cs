using System.Reflection;
using System.Runtime.InteropServices;

[assembly: AssemblyTitle("FormulaStudio.WordAddin")]
[assembly: AssemblyDescription("Formula Studio Word 加载项：截图识别、LaTeX 与 Word 原生公式互转")]
[assembly: AssemblyConfiguration("")]
[assembly: AssemblyCompany("ZJL")]
[assembly: AssemblyProduct("Formula Studio")]
[assembly: AssemblyCopyright("Copyright © ZJL 2026")]
[assembly: AssemblyTrademark("")]
[assembly: AssemblyCulture("")]

// 加载项不向 COM 暴露托管类型：Word 只通过 VSTO 运行时加载 ThisAddIn。
[assembly: ComVisible(false)]

[assembly: Guid("4f2c6a5e-1b7d-4c3a-9f60-2d8b7e4a1c55")]

// 与引擎版本基线（app/__init__.py）保持一致，安装器与 hello 握手都会校验。
[assembly: AssemblyVersion("2.5.7.0")]
[assembly: AssemblyFileVersion("2.5.7.0")]
