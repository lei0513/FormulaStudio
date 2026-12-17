import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QPushButton
from app.ui.main import MainWindow
from docx_helpers import extract_docx
from app.ocr.results import formula_blocks
from office_support import requires_office

@requires_office
class OcrWordExportTests(unittest.TestCase):
    def test_comments_and_multiple_formulas(self):
        self.assertEqual(formula_blocks('% 公式组一\n\\frac{1}{2}\n\nx^2\n\n% 公式组二\ny^2'),[r'\frac{1}{2}','x^2','y^2'])

    def test_blank_rejected(self):
        with self.assertRaises(ValueError):formula_blocks(' \n ')
    def test_lines_groups_and_display_fences(self):
        self.assertEqual(formula_blocks('x=1\nx=2'),['x=1','x=2'])
        self.assertEqual(formula_blocks('{\\large x\n\ny}\nz'),['{\\large x\n\ny}','z'])
        self.assertEqual(formula_blocks('$$\nx=1\n$$\ny=2'),['x=1','y=2'])
        self.assertEqual(formula_blocks(r'\%+1 % comment'),[r'\%+1'])

    def test_button_exports_corrected_results_as_native_equations(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            window=MainWindow(Path(d)/'data')
            try:
                window.ocr_result.setPlainText('\\frac{1}{2}\n\nx^{3}')
                target=Path(d)/'识别结果.docx'
                with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=(str(target),'')):
                    button=next(b for b in window.tabs.widget(1).findChildren(QPushButton) if b.text()=='导出 DOCX（Word/WPS）')
                    button.click()
                result=extract_docx(target)
                self.assertEqual([r['latex'] for r in result],[r'\frac{1}{2}','x^{3}'])
            finally:window.close()
