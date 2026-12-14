import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEventLoop,QTimer,QCoreApplication,QEvent

# Keep one QApplication alive until all WebEngine pages are destroyed.
_APP=QApplication.instance() or QApplication([])

class VisualEditorTests(unittest.TestCase):
    def test_add_column_button_grows_matrix_and_can_undo(self):
        import tempfile
        from pathlib import Path
        from PySide6.QtWidgets import QPushButton
        from app.ui.main import MainWindow
        from app.converters.core import latex_to_mathml,parse
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder))
            def snapshot():
                result=[];w.visual.snapshot(result.append);self.wait_for(lambda:bool(result));return result[0]
            def shape():
                root=parse(latex_to_mathml(snapshot()))
                rows=root.findall('.//{http://www.w3.org/1998/Math/MathML}mtr')
                return [len(row) for row in rows]
            try:
                buttons=[b for b in w.findChildren(QPushButton) if b.text()=='增列']
                self.assertEqual(len(buttons),1,'Missing matrix add-column button')
                self.wait_for(lambda:w.visual.ready)
                w.editor.setPlainText(r'\begin{pmatrix}1&2\\3&4\end{pmatrix}')
                self.wait_for(lambda:not w.source_timer.isActive())
                w.visual.command('moveToMathfieldStart');w.visual.command('moveToNextChar')
                buttons[0].click()
                self.assertEqual(shape(),[3,3])
                self.assertEqual(snapshot().count(r'\placeholder{}'),2,'Each new column cell needs an editable box')
                self.assertIn('1',snapshot());self.assertIn('4',snapshot())
                w.visual.command('undo');self.assertEqual(shape(),[2,2])
                w.visual.command('redo')
                self.assertEqual(snapshot().count(r'\placeholder{}'),2,snapshot())
                w.visual.insert('9')
                self.assertEqual(snapshot().count(r'\placeholder{}'),1)
                self.assertIn('9',snapshot())
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
    def test_catalog_keeps_integral_and_sum_example_letters(self):
        import tempfile
        from pathlib import Path
        from app.ui.main import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder))
            try:
                self.wait_for(lambda:w.visual.ready)
                for source in [r'\int_{a}^{b}',r'\sum_{a}^{b}',r'\prod_{a}^{b}']:
                    w.editor.setPlainText('');self.wait_for(lambda:not w.source_timer.isActive())
                    button=next(b for b in w.symbol_panel.symbol_buttons['大型运算符'] if b.property('latex')==source)
                    button.click()
                    self.wait_for(lambda:bool(w.editor.toPlainText()))
                    self.assertNotIn(r'\placeholder',w.editor.toPlainText())
                    self.assertIn('a',w.editor.toPlainText());self.assertIn('b',w.editor.toPlainText())
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
    def test_expanded_source_title_does_not_overlap_text(self):
        import tempfile
        from pathlib import Path
        from app.ui.main import MainWindow
        from PySide6.QtWidgets import QGroupBox,QStyleOptionGroupBox,QStyle
        from PySide6.QtCore import QPoint
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder));w.resize(900,700);w.show()
            try:
                self.assertTrue(w.source_group.isChecked())
                self.assertFalse(w.editor.isHidden())
                from PySide6.QtGui import QAction
                action=next(a for a in w.findChildren(QAction) if a.text()=='显示 LaTeX 源码')
                self.assertTrue(action.isChecked())
                w.source_group.setChecked(True);_APP.processEvents()
                header=w.source_group
                if isinstance(header,QGroupBox):
                    option=QStyleOptionGroupBox();header.initStyleOption(option)
                    rect=header.style().subControlRect(QStyle.CC_GroupBox,option,QStyle.SC_GroupBoxLabel,header)
                else:rect=header.rect()
                title_bottom=header.mapToGlobal(rect.bottomLeft()).y()
                editor_top=w.editor.mapToGlobal(QPoint(0,0)).y()
                self.assertGreater(editor_top,title_bottom,'Source text overlaps its title')
            finally:
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);_APP.processEvents()
    def wait_for(self, predicate, timeout=15000):
        loop=QEventLoop(); timer=QTimer(); timer.setInterval(30)
        timer.timeout.connect(lambda: loop.quit() if predicate() else None)
        timer.start(); QTimer.singleShot(timeout,loop.quit); loop.exec();timer.stop()
        self.assertTrue(predicate(),'Editor operation timed out')

    def test_structure_editing_undo_and_snapshot(self):
        from app.ui.visual_editor import VisualEditor
        app=QApplication.instance() or QApplication([])
        view=VisualEditor(); changes=[];view.latexChanged.connect(changes.append)
        view.set_latex('x')
        try:
            self.wait_for(lambda:view.ready)
            view.command('selectAll');view.insert(r'\frac{#?}{#?}')
            view.insert('a');view.command('moveToNextPlaceholder');view.insert('b')
            result=[];view.snapshot(result.append)
            self.wait_for(lambda:bool(result))
            self.assertEqual(result[-1],r'\frac{a}{b}')
            self.assertTrue(changes)
            view.command('undo');result=[];view.snapshot(result.append)
            self.wait_for(lambda:bool(result))
            self.assertNotEqual(result[-1],r'\frac{a}{b}')
            view.set_latex(r'\begin{pmatrix}1&2\\3&4\end{pmatrix}')
            result=[];view.snapshot(result.append);self.wait_for(lambda:bool(result))
            self.assertIn('pmatrix',result[-1]);self.assertIn('4',result[-1])
            view.command('selectAll');view.apply_size(6)
            result=[];view.snapshot(result.append);self.wait_for(lambda:bool(result))
            self.assertIn(r'\large',result[-1])
        finally:
            view.close();view.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()

    def test_main_window_sync_and_word_clipboard(self):
        import tempfile
        from pathlib import Path
        from app.ui.main import MainWindow
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder))
            try:
                self.assertEqual(w.editor.toPlainText(),'')
                self.assertTrue(hasattr(w,'visual'),'Missing visual formula editor')
                self.wait_for(lambda:w.visual.ready)
                w.editor.setPlainText(r'\frac{c}{d}')
                self.wait_for(lambda:not w.source_timer.isActive())
                w.visual.command('selectAll');w.visual.insert(r'\sqrt{z}')
                app.clipboard().setText('before-copy')
                w.copy_current_word()
                self.wait_for(lambda:'msqrt' in app.clipboard().text())
                self.wait_for(lambda:'sqrt' in w.editor.toPlainText())
                w.copy_word()
                self.assertIn('msqrt',app.clipboard().mimeData().text())
                w.visual.command('undo')
                self.wait_for(lambda:'frac' in w.editor.toPlainText())
                w.visual.command('selectAll');w.visual.insert(r'\frac{#?}{#?}')
                self.wait_for(lambda:'placeholder' in w.editor.toPlainText())
                app.clipboard().setText('keep')
                w.copy_word()
                self.assertIn('◻',app.clipboard().text())
                w.editor.setPlainText('x=1\n\n'+r'\begin{pmatrix}1&2\\3&4\end{pmatrix}')
                self.wait_for(lambda:not w.source_timer.isActive())
                result=[];w.visual.snapshot(result.append);self.wait_for(lambda:bool(result))
                w.visual_changed(result[0])
                from app.ocr.results import formula_blocks
                self.assertEqual(len(formula_blocks(w.editor.toPlainText())),2)
                self.assertIn('pmatrix',w.editor.toPlainText())
                from PySide6.QtWidgets import QPushButton
                from unittest.mock import patch
                quick=next(b for b in w.symbol_panel.symbol_buttons['根号'] if b.property('latex')==r'\sqrt{#?}')
                w.editor.setPlainText(r'\frac{abc}{')
                with patch.object(w,'error') as error:
                    quick.click();app.processEvents()
                    error.assert_called_once()
                self.assertEqual(w.editor.toPlainText(),r'\frac{abc}{')
                w.editor.setPlainText('newvalue')
                quick.click()
                self.wait_for(lambda:'sqrt' in w.editor.toPlainText())
                self.assertIn('newvalue',w.editor.toPlainText())
            finally:
                app.clipboard().clear()
                w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()
