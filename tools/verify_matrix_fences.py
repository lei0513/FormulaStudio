"""Verify real Word paste and render the reported sparse matrix regression."""
import sys,json,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lxml import etree as E
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.word_com import dispatch_word
from app.ui.main import MainWindow
from app.clipboard import mathml_mime
from app.converters.core import NS

ROOT=Path(__file__).resolve().parents[1]
SOURCE=r'a^2+b^2=c^2\begin{bmatrix} & \cdots & {\square}\\\vdots & \ddots & \vdots\\{\square} & \cdots & {\square}\end{bmatrix}'
app=QApplication([]);clipboard=app.clipboard();previous=QMimeData()
if clipboard.mimeData():
    for fmt in clipboard.mimeData().formats():previous.setData(fmt,clipboard.mimeData().data(fmt))
word=None;doc=None;window=None;report=[]
try:
    with tempfile.TemporaryDirectory() as folder:
        window=MainWindow(Path(folder));window.resize(900,700);window.show()
        window.editor.setPlainText(SOURCE);window.source_group.setChecked(True)
        deadline=time.monotonic()+20
        while (not window.visual.ready or window.source_timer.isActive()) and time.monotonic()<deadline:QTest.qWait(50)
        assert window.visual.ready and not window.source_timer.isActive()
        QTest.qWait(500);window.grab().save(str(ROOT/'docs/第2版修正-源码展开.png'))
        word=dispatch_word()
        for kind,font in [('native-rtf','Cambria Math'),('mathml',None)]:
            clipboard.setMimeData(mathml_mime([SOURCE],font));QTest.qWait(300)
            doc=word.Documents.Add();doc.Content.Paste()
            root=E.fromstring(doc.Content.WordOpenXML.encode('utf-8'))
            delimiter=root.find('.//m:d',NS)
            assert delimiter is not None,kind
            assert len(delimiter.findall('m:e/m:m/m:mr',NS))==3,kind
            grow=[]
            for i in range(1,doc.OMaths.Item(1).Functions.Count+1):
                fn=doc.OMaths.Item(1).Functions.Item(i)
                try:grow.append(bool(fn.Delim.Grow))
                except Exception:pass
            assert grow and all(grow),(kind,grow)
            report.append({'format':kind,'native_equations':doc.OMaths.Count,'matrix_rows':3,'delimiter_grow':grow})
            if kind=='native-rtf':
                doc.SaveAs2(str(ROOT/'docs/第2版修正-Word矩阵.docx'),FileFormat=16,AddToRecentFiles=False)
                doc.ExportAsFixedFormat(str(ROOT/'docs/第2版修正-Word矩阵.pdf'),17)
            doc.Close(False);doc=None
        (ROOT/'docs/第2版修正-Word矩阵实测.json').write_text(json.dumps({'word_version':word.Version,'cases':report},ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report),flush=True)
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(previous)
    if window is not None:window.close()
    app.processEvents()
