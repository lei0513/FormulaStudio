import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest,tempfile
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from PySide6.QtWidgets import QApplication
from app.math_fonts import validate_math_font
from app.clipboard import mathml_mime
from app.word_export import export_docx
from app.ui.main import MainWindow
from office_support import requires_office

@requires_office
class FontSyncTests(unittest.TestCase):
    def test_rtf_preserves_math_alphabets(self):
        from app.math_rtf import math_rtf
        rtf=math_rtf([r'\mathbb{ABC}+\mathcal{ABC}+\mathfrak{ABC}'],'Cambria Math').decode()
        self.assertIn(r'\mscr3',rtf)
        self.assertIn(r'\mscr1',rtf)
        self.assertIn(r'\mscr2',rtf)
    def test_export_font_validation(self):
        self.assertEqual(validate_math_font('Cambria Math'),'Cambria Math')
        with self.assertRaises(ValueError):validate_math_font('Missing Math Font 12345')
    def test_clipboard_font_and_rtf(self):
        mime=mathml_mime([r'\frac{x}{2}'],'Cambria Math')
        root=E.fromstring(mime.text().encode())
        self.assertEqual(root.get('mathfamily'),'Cambria Math')
        rtf=bytes(mime.data('text/rtf')).decode('ascii')
        self.assertIn('Cambria Math;',rtf)
        self.assertIn(r'\mmath',rtf)
    def test_docx_font_is_explicit_on_runs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'font.docx';export_docx([r'x+\frac{a}{b}'],p,'Cambria Math')
            with ZipFile(p) as z:
                root=E.fromstring(z.read('word/document.xml'))
                ns={'m':'http://schemas.openxmlformats.org/officeDocument/2006/math','w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                for run in root.findall('.//m:r',ns):
                    self.assertEqual(run.find('w:rPr/w:rFonts',ns).get('{'+ns['w']+'}ascii'),'Cambria Math')
    def test_saving_export_font_keeps_fixed_icons(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                w.symbol_panel.symbol_buttons['根号'][0].setProperty('rendered',True)
                w.font.setCurrentText('Cambria Math');w.save_settings()
                self.assertTrue(w.symbol_panel.symbol_buttons['根号'][0].property('rendered'))
                self.assertIn('固定字体',w.font_status.text())
                w.font.setCurrentText('Missing Math Font 12345')
                with self.assertRaises(ValueError):w.save_settings()
                self.assertEqual(w.settings.values['font'],'Cambria Math')
            finally:w.close()
