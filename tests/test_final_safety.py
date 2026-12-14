import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_visual_editor as visual_tests
from PySide6.QtCore import QCoreApplication,QEvent
from app.ui.main import MainWindow
from app.converters.core import omml_to_latex,M

class FinalSafetyTests(unittest.TestCase):
    def test_new_document_preserves_previous_unsaved_formula(self):
        with tempfile.TemporaryDirectory() as folder:
            data=Path(folder);w=MainWindow(data);w.editor.setPlainText('x=9')
            w.new_formula();w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            self.assertEqual((data/'previous-draft.tex').read_text(encoding='utf-8'),'x=9')
    def test_failed_draft_save_keeps_editor_open_and_usable(self):
        with tempfile.TemporaryDirectory() as folder:
            data=Path(folder);w=MainWindow(data);w.editor.setPlainText('x=7')
            (data/'draft.tex').mkdir()
            try:
                with patch.object(w,'error') as error:
                    self.assertFalse(w.close())
                    self.assertFalse(w.closed)
                    self.assertEqual(w.editor.toPlainText(),'x=7');error.assert_called_once()
            finally:
                (data/'draft.tex').rmdir();w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_corrupt_draft_does_not_prevent_startup_and_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            data=Path(folder);(data/'draft.tex').write_bytes(b'\xff\xfe\xff')
            w=MainWindow(data)
            try:
                self.assertEqual(w.editor.toPlainText(),'')
                self.assertTrue(any(p.read_bytes()==b'\xff\xfe\xff' for p in data.glob('draft.invalid*.tex')))
                w.ocr_result.setPlainText('z=8')
            finally:w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            again=MainWindow(data)
            try:self.assertEqual(again.ocr_result.toPlainText(),'z=8')
            finally:again.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)

    def test_word_literal_text_stays_literal_when_converted(self):
        from lxml import etree as E
        root=E.Element('{'+M+'}oMath');run=E.SubElement(root,'{'+M+'}r');pr=E.SubElement(run,'{'+M+'}rPr');E.SubElement(pr,'{'+M+'}nor');E.SubElement(run,'{'+M+'}t').text='a_b % {x}'
        source=omml_to_latex(E.tostring(root,encoding='unicode'))
        self.assertEqual(source,r'\text{a\_b \% \{x\}}')
