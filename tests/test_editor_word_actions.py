import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from lxml import etree as E
from PySide6.QtWidgets import QApplication,QPushButton,QMessageBox
from PySide6.QtGui import QShortcut
from app.ui.main import MainWindow
from docx_helpers import extract_docx
from office_support import requires_office

@requires_office
class EditorWordTests(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        self.temp=tempfile.TemporaryDirectory();self.w=MainWindow(Path(self.temp.name)/'data')
        self.w.editor.setPlainText(r'\frac{1}{2}')
    def tearDown(self):self.w.close();self.temp.cleanup()
    def test_editor_copy_uses_mathml_instead_of_old_html(self):
        self.w.editor.setPlainText(r'\frac{c}{d}')
        self.w.ocr_result.setPlainText('other')
        button=next(b for b in self.w.tabs.widget(0).findChildren(QPushButton) if b.text()=='复制 MathML（Word）')
        button.click()
        mime=self.app.clipboard().mimeData()
        self.assertFalse(mime.hasHtml())
        root=E.fromstring(mime.text().encode())
        ns={'m':'http://www.w3.org/1998/Math/MathML'}
        self.assertEqual(root.find('.//m:mfrac/m:mrow/m:mi',ns).text,'c')
    def test_editor_direct_export_uses_current_formulas(self):
        self.w.editor.setPlainText('\\frac{1}{2}\n\nx^{3}')
        target=Path(self.temp.name)/'公式'
        with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=(str(target),'')):
            button=next(b for b in self.w.tabs.widget(0).findChildren(QPushButton) if b.text()=='导出 DOCX（Word/WPS）')
            button.click()
        self.assertEqual([r['latex'] for r in extract_docx(str(target)+'.docx')],[r'\frac{1}{2}','x^{3}'])
    def test_cancel_export_creates_no_file(self):
        with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=('','')):
            self.w.export_editor_word()
        self.assertEqual(list(Path(self.temp.name).glob('*.docx')),[])
    def test_empty_copy_preserves_clipboard(self):
        self.w.editor.clear();self.app.clipboard().setText('keep')
        with self.assertRaises(ValueError):self.w.copy_word()
        self.assertEqual(self.app.clipboard().text(),'keep')
    def test_copy_shortcut_reports_invalid_input(self):
        self.w.editor.clear()
        shortcut=next(s for s in self.w.findChildren(QShortcut) if s.key().toString()=='Ctrl+Shift+W')
        with patch.object(self.w,'error') as error:
            shortcut.activated.emit()
            error.assert_called_once()
    def test_other_exports_preserve_rows_and_uppercase_extension(self):
        self.w.editor.setPlainText('x=1\nx=2')
        for suffix in ('.DOCX','.XML','.MML'):
            target=Path(self.temp.name)/('rows'+suffix)
            with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=(str(target),'')):
                self.w.export_formula()
            if suffix=='.DOCX':self.assertEqual(len(extract_docx(target)),2)
            else:
                root=E.fromstring(target.read_bytes())
                ns='http://www.w3.org/1998/Math/MathML' if suffix=='.MML' else 'http://schemas.openxmlformats.org/officeDocument/2006/math'
                tag='mtr' if suffix=='.MML' else 'oMath'
                self.assertEqual(len(root.findall('.//{'+ns+'}'+tag)),2)
    def test_mathml_file_export_does_not_require_office(self):
        target=Path(self.temp.name)/'math.mml'
        with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=(str(target),'')),patch('app.converters.core.office_xsl',side_effect=RuntimeError('No Office')):
            self.w.export_formula()
        self.assertIn('math',E.fromstring(target.read_bytes()).tag)
    @patch('app.ui.main.QMessageBox.question',return_value=QMessageBox.Yes)
    def test_ocr_result_sent_to_editor(self,question):
        self.w.ocr_result.setPlainText('x=2')
        self.w.use_ocr()
        self.assertEqual(self.w.editor.toPlainText(),'x=2')
        self.w.ocr_result.setPlainText(r'\frac{a')
        self.w.use_ocr()
        self.assertEqual(self.w.editor.toPlainText(),r'\frac{a')
    def test_invalid_copy_and_export_preserve_existing_data(self):
        self.w.editor.setPlainText(r'\frac{a}')
        self.app.clipboard().setText('keep')
        with self.assertRaises(ValueError):self.w.copy_word()
        self.assertEqual(self.app.clipboard().text(),'keep')
        target=Path(self.temp.name)/'keep.docx';target.write_bytes(b'keep')
        with patch('app.ui.main.QFileDialog.getSaveFileName',return_value=(str(target),'')),self.assertRaises(ValueError):self.w.export_editor_word()
        self.assertEqual(target.read_bytes(),b'keep')
