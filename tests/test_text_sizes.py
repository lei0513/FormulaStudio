import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile,unittest
from pathlib import Path
from PySide6.QtWidgets import QApplication
from app.ui.main import MainWindow
from app.text_sizes import SIZES
from app.converters.core import latex_to_mathml,latex_to_omml,parse,NS
from office_support import requires_office

@requires_office
class TextSizeTests(unittest.TestCase):
    def test_wrap_selection_and_undo(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                self.assertEqual(len(w.size_button.menu().actions()),9)
                w.editor.setPlainText('x+1');w.editor.selectAll()
                w.apply_text_size('large')
                self.assertEqual(w.editor.toPlainText(),r'{\large x+1}')
                w.editor.undo();self.assertEqual(w.editor.toPlainText(),'x+1')
                w.editor.clear();w.apply_text_size('tiny')
                self.assertEqual(w.editor.toPlainText(),r'\tiny{ }')
                self.assertEqual(w.editor.textCursor().position(),len(r'\tiny{'))
                self.assertFalse(w.editor.textCursor().hasSelection())
                w.editor.setPlainText('x=1\n\nx=2');w.editor.selectAll();w.apply_text_size('large')
                self.assertEqual(w.editor.toPlainText(),'{\\large x=1}\n\n{\\large x=2}')
            finally:w.close()
    def test_sizes_convert_to_mathml_and_word(self):
        self.assertIn('mathsize="0.8em"',latex_to_mathml(r'{\footnotesize x}'))
        for _,command,_ in SIZES:
            with self.subTest(command=command):
                self.assertIn('mathsize',latex_to_mathml('{\\'+command+' x}'))
                root=parse(latex_to_omml('{\\'+command+' x}'))
                run=root.find('.//m:r',NS)
                ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                self.assertIsNotNone(run.find('w:rPr/w:sz',ns))
