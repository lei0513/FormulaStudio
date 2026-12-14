import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEventLoop,QTimer
from app.ocr.service import segment_image,recognize_many
from app.ocr.results import formula_blocks
from app.ui.main import MainWindow

FIXTURE=Path(__file__).parent/'fixtures/three_formulas.png'

class MultilineTests(unittest.TestCase):
    def test_incomplete_recognition_remains_editable(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                text=r'\begin{matrix}a & b'
                w.show_ocr_result(text)
                self.assertEqual(w.ocr_result.toPlainText(),text)
                self.assertIn('校正',w.ocr_info.text())
            finally:w.close()
    def test_three_fractions_at_different_scales(self):
        with Image.open(FIXTURE) as image:
            for scale in (0.5,1,2,3):
                with self.subTest(scale=scale):
                    scaled=image.resize((int(image.width*scale),int(image.height*scale)))
                    boxes=segment_image(scaled)
                    self.assertEqual(len(boxes),3)
                    for box,(top,bottom) in zip(boxes,[(34,86),(168,220),(268,320)]):
                        self.assertLessEqual(box[1],int(top*scale))
                        self.assertGreaterEqual(box[3],int(bottom*scale))
    def test_each_row_recognized_in_order(self):
        with Image.open(FIXTURE) as image,patch('app.ocr.service.recognize',side_effect=['x=1','x=2','x=3']) as model:
            results=recognize_many(image,'cpu','models')
            self.assertEqual([r['latex'] for r in results],['x=1','x=2','x=3'])
            self.assertEqual(model.call_count,3)
    def test_default_multiline_recognition(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                self.assertTrue(w.multi.isChecked())
                with Image.open(FIXTURE) as image:w.set_image(image)
                results=[{'box':(0,0,10,10),'latex':t} for t in ['x=1','x=2','x=3']]
                with patch('app.ui.main.recognize_many',return_value=results) as model:
                    w.run_ocr()
                    loop=QEventLoop();w.worker.finished.connect(loop.quit);QTimer.singleShot(5000,loop.quit);loop.exec();app.processEvents()
                    self.assertEqual(len(formula_blocks(w.ocr_result.toPlainText())),3)
                    self.assertEqual(model.call_args.args[1],'cpu')
            finally:
                if w.worker is not None:w.worker.wait()
                w.close()
