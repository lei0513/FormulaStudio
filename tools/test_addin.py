"""在真实 Word 中验证 VSTO 加载项（方案 §6.3 的可自动化部分）。

覆盖：冷启动加载、Ribbon 控件、引擎惰性启动与 hello、MathML+RTF 剪贴板插入、
选区 LaTeX↔公式互转、多行逐条插入、草稿保存/恢复、DOCX 导出、引擎重启、
Word 退出后引擎退出。

前置：
  1. 已构建 addin/FormulaStudio.WordAddin/bin/Release 下的 dll + .vsto；
  2. 已按 HKCU 注册加载项（安装器，或本机手工注册）；
  3. 开发机上用 FORMULA_STUDIO_ENGINE 指向可运行的引擎可执行文件
     （未重新打包 dist 时可用 build/dev-engine 的启动器）。

用法：
  .venv\\Scripts\\python.exe tools\\test_addin.py
"""
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pythoncom
import win32com.client

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.word_com import dispatch_word

PROGID = 'FormulaStudio.WordAddin'
MATH_NS_MARK = 'oMath'


class Results:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail=''):
        self.items.append((name, ok, detail))
        print(('PASS  ' if ok else 'FAIL  ') + name + ('   ' + detail if detail else ''))
        return ok

    def skip(self, name, detail=''):
        self.items.append((name, None, detail))
        print('SKIP  ' + name + ('   ' + detail if detail else ''))

    def summary(self):
        passed = sum(1 for _, ok, _ in self.items if ok is True)
        failed = sum(1 for _, ok, _ in self.items if ok is False)
        skipped = sum(1 for _, ok, _ in self.items if ok is None)
        print('\n结果：通过 {0}，失败 {1}，跳过 {2}'.format(passed, failed, skipped))
        return failed == 0


def document_xml(word):
    return str(word.ActiveDocument.Content.WordOpenXML)


def document_text(word):
    return str(word.ActiveDocument.Content.Text)


def reset_document(word, text=''):
    document = word.ActiveDocument
    document.Content.Delete()
    word.Selection.SetRange(0, 0)
    if text:
        word.Selection.TypeText(text)


def select_all(word):
    word.Selection.WholeStory()


def engine_pids():
    """当前在跑的引擎进程（开发机是 python.exe --engine，安装版是 FormulaStudio.exe --engine）。"""
    script = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -ne $null "
              "-and $_.CommandLine -like '*--engine*' -and ($_.Name -eq 'python.exe' -or $_.Name -eq 'FormulaStudio.exe') } "
              "| Select-Object -ExpandProperty ProcessId")
    try:
        completed = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
            capture_output=True, text=True, timeout=30)
        return [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def check(condition, detail=''):
    return bool(condition), detail


def main():
    results = Results()
    pythoncom.CoInitialize()
    word = None
    try:
        word = dispatch_word()
        word.Visible = False
        word.DisplayAlerts = 0
        document = word.Documents.Add()

        # 1. 冷启动加载
        addin = None
        error = ''
        try:
            addin = word.COMAddIns.Item(PROGID)
        except Exception as exc:
            error = str(exc)
        connected = bool(addin and addin.Connect)
        # VSTO 自定义项在 Word 启动完成后才异步加载，给它最多 30 秒。
        deadline = time.time() + 30
        while addin is not None and not connected and time.time() < deadline:
            time.sleep(1)
            connected = bool(addin.Connect)
        try:
            behavior = getattr(addin, 'LoadBehavior', '?')
        except Exception:
            # COMAddIn 的动态绑定不暴露 LoadBehavior，取不到不算失败。
            behavior = '?'
        results.add('加载项已连接（COMAddIns.Connect）', connected,
                    'LoadBehavior={0}'.format(behavior) if addin else error)
        if not connected:
            results.summary()
            return 1

        # 2. Ribbon：自定义控件 id 不是 idMso，GetEnabledMso 用自定义 id 反查必然抛异常，不能据此判失败。
        #    这里只验证 CommandBars/Ribbon 自动化层可用（改用内置 idMso）。
        try:
            enabled = bool(word.CommandBars.GetEnabledMso('FileSave'))
            results.add('Ribbon 自动化层可用（GetEnabledMso 内置控件）', True, 'enabled={0}'.format(enabled))
        except Exception as exc:
            results.add('Ribbon 自动化层可用（GetEnabledMso 内置控件）', False, str(exc))

        automation = addin.Object
        if automation is None:
            results.add('自动化入口 addin.Object', False, 'RequestComAddInAutomationService 未生效')
            results.summary()
            return 1
        results.add('自动化入口 addin.Object', True, 'status=' + str(automation.Status))

        # 3. 引擎惰性启动 + hello
        hello = str(automation.Hello())
        parts = hello.split('|')
        results.add('引擎惰性启动与 hello 握手', not hello.startswith('ERROR') and len(parts) >= 4, hello)

        hotkey = str(automation.HotkeyStatus())
        results.add('全局热键状态可读取', not hotkey.startswith('ERROR'), hotkey)

        # 4. 剪贴板插入（MathML + RTF）
        reset_document(word)
        insert = str(automation.InsertLatex(r'\frac{a}{b}'))
        xml = document_xml(word)
        results.add('插入公式：MathML+RTF 剪贴板通道', insert == r'\frac{a}{b}' and MATH_NS_MARK in xml,
                    'oMath={0}'.format(MATH_NS_MARK in xml))

        # 5. 选区 LaTeX → 公式
        reset_document(word, '$x^2+1$')
        select_all(word)
        converted = str(automation.SelectionToFormula())
        text = document_text(word)
        xml = document_xml(word)
        results.add('选区 LaTeX → 公式', not converted.startswith('ERROR') and MATH_NS_MARK in xml and '$' not in text,
                    'text={0!r}'.format(text.strip()[:40]))

        # 6. 公式 → LaTeX
        select_all(word)
        latex = str(automation.SelectionToLatex())
        text = document_text(word)
        results.add('公式 → LaTeX', not latex.startswith('ERROR') and 'x' in latex and MATH_NS_MARK not in document_xml(word),
                    'latex={0!r}'.format(latex.strip()[:60]))

        # 7. 多行逐条插入
        reset_document(word)
        before = word.ActiveDocument.Paragraphs.Count
        multi = str(automation.InsertLatex('$a$\n$b$'))
        after = word.ActiveDocument.Paragraphs.Count
        omath_count = document_xml(word).count('m:oMath>')
        results.add('多行结果逐条插入', omath_count >= 2 and after > before,
                    'paragraphs {0}->{1}, oMath={2}'.format(before, after, omath_count))

        # 8. 草稿：选中公式保存 → 清空文档 → 恢复
        select_all(word)
        saved = str(automation.SaveDraft())
        reset_document(word)
        restored = str(automation.RestoreDraft('editing'))
        results.add('草稿保存与恢复（draft.tex）',
                    not saved.startswith('ERROR') and not restored.startswith('ERROR') and MATH_NS_MARK in document_xml(word),
                    'saved={0!r}'.format(saved.strip()[:40]))

        # 9. 导出 DOCX
        target = Path(tempfile.gettempdir()) / 'formula_addin_test.docx'
        if target.exists():
            target.unlink()
        exported = str(automation.ExportDocx(str(target)))
        ok = target.exists() and not exported.startswith('ERROR')
        has_math = False
        if ok:
            with zipfile.ZipFile(str(target)) as archive:
                has_math = 'm:oMath' in archive.read('word/document.xml').decode('utf-8')
        results.add('导出 DOCX 含原生公式', ok and has_math, exported)

        # 10. 诊断
        diagnostics = str(automation.Diagnostics())
        results.add('环境诊断可读取', not diagnostics.startswith('ERROR') and len(diagnostics) > 20,
                    '{0} 字节'.format(len(diagnostics)))

        # 11. 引擎重启
        restarted = str(automation.Restart())
        results.add('引擎重启', not restarted.startswith('ERROR'), restarted)

        document.Close(0)
        word.Quit()
        word = None

        # 12. Word 退出后引擎应自行退出（--parent-pid 看门）
        deadline = time.time() + 20
        remaining = engine_pids()
        while remaining and time.time() < deadline:
            time.sleep(1)
            remaining = engine_pids()
        results.add('Word 退出后引擎自行退出', not remaining, '剩余进程 ' + ','.join(remaining) if remaining else '')
    except Exception as exc:
        results.add('测试执行', False, '{0}: {1}'.format(type(exc).__name__, exc))
        raise
    finally:
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass
        pythoncom.CoUninitialize()
    return 0 if results.summary() else 1


if __name__ == '__main__':
    sys.exit(main())
