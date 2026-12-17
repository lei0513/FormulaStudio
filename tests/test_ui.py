import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from PySide6.QtWidgets import QApplication
from app.ui.main import MainWindow

class UiTests(unittest.TestCase):
    def test_editor_and_remaining_tabs(self):
        import tempfile
        from pathlib import Path
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            window=MainWindow(Path(d))
            self.assertEqual([window.tabs.tabText(i) for i in range(window.tabs.count())],["公式编辑","截图与高级识别","系统设置"])
            window.editor.setPlainText(r'\frac{1}{2}')
            self.assertEqual(window.editor.toPlainText(),r"\frac{1}{2}")
            window.close()
