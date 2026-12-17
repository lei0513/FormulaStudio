"""Check a disposable Word document; restore the user's clipboard afterwards."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.clipboard import mathml_mime
from app.word_com import dispatch_word

app=QApplication([])
clipboard=app.clipboard()
previous=QMimeData()
current=clipboard.mimeData()
if current:
    for fmt in current.formats():previous.setData(fmt,current.data(fmt))
word=None;doc=None
try:
    word=dispatch_word()
    doc=word.Documents.Add()
    clipboard.setMimeData(mathml_mime([r'\frac{a}{b}']))
    QTest.qWait(500)
    doc.Content.Paste()
    count=doc.OMaths.Count
    print('Word version:',word.Version,'Native pasted equations:',count,flush=True)
    assert count==1
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(previous)
    app.processEvents()
