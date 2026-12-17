import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
import tempfile
from pathlib import Path
from lxml import etree as E
from PySide6.QtWidgets import QApplication, QPushButton
from app.ui.main import MainWindow
from app.clipboard import mathml_mime

NS={'m':'http://www.w3.org/1998/Math/MathML'}

class MathmlClipboardTests(unittest.TestCase):
    def test_mathml_source_and_native_formats_without_html(self):
        mime=mathml_mime([r'\frac{a}{b}'])
        root=E.fromstring(mime.text().encode())
        self.assertIsNotNone(root.find('.//m:mfrac',NS))
        self.assertFalse(mime.hasHtml())
        self.assertTrue(mime.hasFormat('application/x-qt-windows-mime;value="MathML"'))
        self.assertEqual(bytes(mime.data('application/mathml+xml')).decode(),mime.text())

    def test_multiple_formulas_are_valid_mathml(self):
        mime=mathml_mime(['x^2','y^3'])
        root=E.fromstring(mime.text().encode())
        self.assertEqual(len(root.findall('.//m:mtr',NS)),2)
        self.assertFalse(mime.hasHtml())

    def test_button_copies_corrected_result(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                w.ocr_result.setPlainText(r'\frac{c}{d}')
                button=next(b for b in w.tabs.widget(1).findChildren(QPushButton) if b.text()=='复制 MathML（Word）')
                button.click()
                root=E.fromstring(app.clipboard().text().encode())
                self.assertEqual(root.find('.//m:mfrac/m:mrow/m:mi',NS).text,'c')
            finally:w.close()

    def test_empty_keeps_clipboard(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                app.clipboard().setText('keep')
                with self.assertRaises(ValueError):w.copy_ocr_mathml()
                self.assertEqual(app.clipboard().text(),'keep')
            finally:w.close()
