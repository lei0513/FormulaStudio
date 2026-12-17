import json,tempfile,unittest
from pathlib import Path
import test_visual_editor as visual_tests
_APP=visual_tests._APP
from PySide6.QtCore import QCoreApplication,QEvent
from app.ui.main import MainWindow

class OcrPreviewTests(unittest.TestCase):
    wait_for=visual_tests.VisualEditorTests.wait_for
    def test_clear_button_and_horizontal_scroll(self):
        from PySide6.QtWidgets import QPushButton
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder));w.tabs.setCurrentIndex(1);w.show()
            try:
                clear=[b for b in w.tabs.widget(1).findChildren(QPushButton) if b.text()=='清空']
                self.assertEqual(len(clear),1,'Missing OCR clear button')
                self.assertTrue(hasattr(w.ocr_preview,'horizontal_scroll'),'Missing horizontal scrollbar')
                w.set_image(Image.new('RGB',(80,40),'white'))
                source='+'.join(['x^{2}']*35)
                w.show_ocr_result(source)
                p=w.ocr_preview
                self.assertEqual(p.horizontal_scroll.maximum(),0)
                self.wait_for(lambda:p.rendered_source==source)
                self.wait_for(lambda:p.horizontal_scroll.maximum()>0)
                p.horizontal_scroll.setValue(p.horizontal_scroll.maximum())
                # MathLive applies scrolling during its next animation frame.
                # Poll the observed position rather than the first JS response.
                result=[];pending=[False]
                def scrolled():
                    if result and result[-1]['left']>0:return True
                    if not pending[0]:
                        pending[0]=True
                        def received(info):
                            result.append(info);pending[0]=False
                        p.editor.scroll_info(received)
                    return False
                self.wait_for(scrolled)
                w.show_ocr_result('x=1\n\nx=2')
                clear[0].click()
                self.assertEqual(w.ocr_result.toPlainText(),'')
                self.wait_for(lambda:p.rendered_source=='')
                self.assertIsNotNone(w.image)
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
    def test_visual_edits_sync_code_without_resetting_undo_or_other_model(self):
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder));w.tabs.setCurrentIndex(1);w.show()
            try:
                self.assertTrue(hasattr(w.ocr_preview,'editor'),'OCR preview must be editable')
                p=w.ocr_preview;self.wait_for(lambda:p.editor.ready)
                w.show_ocr_result(r'\frac{a}{b}')
                self.wait_for(lambda:p.rendered_source==r'\frac{a}{b}')
                p.editor.command('selectAll');p.editor.insert(r'\sqrt{x}')
                self.wait_for(lambda:'sqrt' in w.ocr_result.toPlainText())
                self.wait_for(lambda:p.rendered_source==r'\sqrt{x}')
                p.editor.command('undo')
                self.wait_for(lambda:'frac' in w.ocr_result.toPlainText())
                p.editor.command('selectAll')
                p.editor.insert(r'\displaylines{x=3\\\begin{pmatrix}1&2\\3&4\end{pmatrix}}')
                self.wait_for(lambda:'x=3' in w.ocr_result.toPlainText())
                from app.ocr.results import formula_blocks
                self.assertEqual(len(formula_blocks(w.ocr_result.toPlainText())),2)
                self.assertIn('pmatrix',w.ocr_result.toPlainText())
                w.ocr_result.setPlainText(r'\frac{new}{')
                p.editor.insert('z')
                _APP.processEvents()
                self.assertEqual(w.ocr_result.toPlainText(),r'\frac{new}{')
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
    def test_ocr_result_preview_updates_after_edit_and_handles_comparisons(self):
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder));w.tabs.setCurrentIndex(1);w.show()
            def state():
                result=[]
                w.ocr_preview.web.page().runJavaScript('JSON.stringify({error:document.getElementById("error").textContent,svg:exportSvg(),text:document.body.textContent})',result.append)
                self.wait_for(lambda:bool(result));return json.loads(result[0])
            try:
                self.assertTrue(hasattr(w,'ocr_preview'),'Missing OCR formula preview')
                self.wait_for(lambda:w.ocr_preview.ready)
                w.show_ocr_result(r'\frac{a}{b}')
                self.wait_for(lambda:w.ocr_preview.rendered_source==r'\frac{a}{b}')
                self.assertIn('data-mml-node="mfrac"',state()['svg'])
                w.ocr_result.setPlainText(r'\sqrt{x}')
                self.wait_for(lambda:w.ocr_preview.rendered_source==r'\sqrt{x}')
                self.assertIn('data-mml-node="msqrt"',state()['svg'])
                w.ocr_result.setPlainText(r'\frac{a}')
                self.wait_for(lambda:w.ocr_preview.rendered_source==r'\frac{a}')
                self.assertTrue(state()['error'])
                w.ocr_result.clear()
                self.wait_for(lambda:w.ocr_preview.rendered_source=='')
                self.assertNotIn('<path',state()['svg'])
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
