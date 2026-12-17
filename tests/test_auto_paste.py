import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
import threading
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import Qt,QEventLoop,QTimer
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from app.ui.main import MainWindow,Worker

class AutoPasteTests(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        self.temp=tempfile.TemporaryDirectory();self.w=MainWindow(Path(self.temp.name))
        self.w.multi.setChecked(False)  # These tests isolate the single-image paste path.
        self.w.tabs.setCurrentIndex(1);self.w.show()
    def tearDown(self):
        if self.w.worker is not None:self.w.worker.wait(5000)
        self.app.processEvents();self.w.close();self.temp.cleanup()
    def image_clipboard(self):
        image=QImage(100,40,QImage.Format_RGB32);image.fill(Qt.white);self.app.clipboard().setImage(image)
    def wait_result(self):
        loop=QEventLoop();self.w.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000,loop.quit);loop.exec();self.app.processEvents()
    def test_button_paste_recognizes_automatically(self):
        self.image_clipboard();self.w.ocr_result.setPlainText('old')
        with patch('app.ui.main.recognize',return_value='x^{2}') as recognize:
            next(b for b in self.w.tabs.widget(1).findChildren(QPushButton) if b.text()=='剪贴板图片').click()
            self.assertIsNotNone(self.w.worker)
            self.wait_result()
            self.assertEqual(self.w.ocr_result.toPlainText(),'x^{2}')
            self.assertEqual(recognize.call_args.args[0].size,(100,40))
            self.assertEqual(recognize.call_count,1)
    def test_ctrl_v_image_recognizes(self):
        self.image_clipboard();self.w.ocr_result.setFocus();self.app.processEvents()
        with patch('app.ui.main.recognize',return_value='y=3'):
            QTest.keyClick(self.w.ocr_result,Qt.Key_V,Qt.ControlModifier)
            self.assertIsNotNone(self.w.worker)
            self.wait_result();self.assertEqual(self.w.ocr_result.toPlainText(),'y=3')
    def test_ctrl_v_text_remains_text_paste(self):
        self.app.clipboard().setText('x+2');self.w.ocr_result.setFocus()
        QTest.keyClick(self.w.ocr_result,Qt.Key_V,Qt.ControlModifier)
        self.assertEqual(self.w.ocr_result.toPlainText(),'x+2')
        self.assertIsNone(self.w.worker)
    def test_busy_paste_does_not_replace_image_or_result(self):
        from PIL import Image
        self.w.set_image(Image.new('RGB',(12,12)));self.w.ocr_result.setPlainText('keep')
        gate=threading.Event();self.w.worker=Worker(lambda:gate.wait(5));self.w.worker.start()
        self.image_clipboard()
        try:
            with patch.object(self.w,'error') as error:
                self.w.paste_image()
                self.assertTrue(error.called)
                self.assertEqual(self.w.image.size,(12,12))
                self.assertEqual(self.w.ocr_result.toPlainText(),'keep')
                self.w.set_image(Image.new('RGB',(24,24)))
                self.assertEqual(self.w.image.size,(12,12))
        finally:gate.set();self.w.worker.wait()
