"""Validate explicit DOCX and rich clipboard fonts in an isolated Word instance."""
import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.word_export import export_docx
from app.clipboard import mathml_mime
from app.word_com import dispatch_word

formulas=[r'\frac{a}{b}',r'x^2+y_1',r'\sum_{i=1}^{n}x_i',r'\begin{pmatrix}a&b\\c&d\end{pmatrix}',r'\mathbb{ABC}+\mathcal{ABC}+\mathfrak{ABC}']
app=QApplication([]);clipboard=app.clipboard();old=QMimeData()
if clipboard.mimeData():
    for fmt in clipboard.mimeData().formats():old.setData(fmt,clipboard.mimeData().data(fmt))
word=None;doc=None
try:
    word=dispatch_word()
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'font.docx';export_docx(formulas,p,'Cambria Math')
        doc=word.Documents.Open(str(p),ReadOnly=True,AddToRecentFiles=False)
        print('DOCX:',doc.OMaths.Count,[doc.OMaths.Item(i).Range.Font.Name for i in range(1,doc.OMaths.Count+1)],flush=True)
        assert doc.OMaths.Count==len(formulas)
        doc.Close(False);doc=None
    doc=word.Documents.Add()
    clipboard.setMimeData(mathml_mime(formulas,'Cambria Math'))
    # Process delayed native clipboard/OLE ownership notifications before a
    # synchronous COM call prevents Qt from servicing its event loop.
    QTest.qWait(500)
    doc.Content.Paste()
    count=doc.OMaths.Count;fonts=[doc.OMaths.Item(i).Range.Font.Name for i in range(1,count+1)]
    print('Clipboard:',count,fonts,flush=True)
    assert count==len(formulas),(count,doc.Content.Text)
    assert all(font=='Cambria Math' for font in fonts)
    from lxml import etree as E
    root=E.fromstring(doc.Content.WordOpenXML.encode('utf-8'))
    scripts=set(root.xpath('//*[local-name()="scr"]/@*[local-name()="val"]'))
    print('Math alphabets:',sorted(scripts),flush=True)
    assert {'double-struck','script','fraktur'}<=scripts
    if '--all-templates' in sys.argv:
        doc.Close(False);doc=None
        from app.symbols import TEMPLATE_GROUPS
        from app.math_rtf import math_rtf
        templates=[s.latex for groups in TEMPLATE_GROUPS.values() for _,items in groups for s in items]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'templates.rtf';p.write_bytes(math_rtf(templates,'Cambria Math'))
            doc=word.Documents.Open(str(p),ReadOnly=True,AddToRecentFiles=False)
            try:
                print('All templates:',doc.OMaths.Count,flush=True)
                assert doc.OMaths.Count==len(templates)
            finally:doc.Close(False);doc=None
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(old);app.processEvents()
