"""Capture the source UI for visual inspection without touching user data."""
import os,sys,tempfile,time
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app.ui.main import MainWindow
app=QApplication([])
with tempfile.TemporaryDirectory(prefix='formula-ui-check-') as data:
    w=MainWindow(Path(data));w.resize(950,780);w.show()
    deadline=time.monotonic()+40
    while not (w.visual.ready and w.ocr_preview.editor.ready):
        assert time.monotonic()<deadline,'UI did not load';QTest.qWait(50)
    w.tabs.setCurrentIndex(2);w.show_diagnostics();QTest.qWait(600)
    target=root/'docs/独立版设置中心.png';assert w.grab().save(str(target))
    w.close();app.processEvents()
print(target)
