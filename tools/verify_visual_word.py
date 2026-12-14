"""Exercise visual editing -> native Word paste in disposable documents."""
import sys,tempfile,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.word_com import dispatch_word
from app.ui.main import MainWindow

app=QApplication([]);clipboard=app.clipboard();previous=QMimeData()
if clipboard.mimeData():
    for fmt in clipboard.mimeData().formats():previous.setData(fmt,clipboard.mimeData().data(fmt))
word=None;doc=None;window=None;report=[]
def wait(predicate):
    deadline=time.monotonic()+20
    while not predicate() and time.monotonic()<deadline:QTest.qWait(40)
    assert predicate(),'Visual editor timed out'
try:
    with tempfile.TemporaryDirectory() as folder:
        window=MainWindow(Path(folder));window.show();wait(lambda:window.visual.ready)
        word=dispatch_word()
        for value in [r'\frac{a}{b}',r'\begin{pmatrix}1&2\\3&4\end{pmatrix}',r'\sum_{i=1}^{n}i^2',r'\int_a^b+\sum_a^b+\prod_a^b',r'\begin{pmatrix}\placeholder{}&\placeholder{}\\\placeholder{}&\placeholder{}\end{pmatrix}']:
            window.visual.command('selectAll');window.visual.insert(value)
            result=[];window.visual.snapshot(result.append);wait(lambda:bool(result))
            wait(lambda:window.editor.toPlainText()==result[0])
            window.copy_word();QTest.qWait(250)
            doc=word.Documents.Add();doc.Content.Paste()
            assert doc.OMaths.Count==1,(value,doc.OMaths.Count)
            if r'\placeholder' in value:
                from lxml import etree as E
                assert ''.join(E.fromstring(doc.Content.WordOpenXML.encode('utf-8')).itertext()).count('◻')==4
                window.grab().save(str(Path(__file__).resolve().parents[1]/'docs/第2版V2.0.3-空矩阵.png'))
            report.append({'latex':result[0],'native_equations':doc.OMaths.Count})
            doc.Close(False);doc=None
        result={'word_version':word.Version,'cases':report}
        target=Path(__file__).resolve().parents[1]/'docs/第2版Word实测.json'
        target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=True),flush=True)
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(previous)
    if window is not None:window.close()
    app.processEvents()
