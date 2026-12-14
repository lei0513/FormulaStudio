"""Final native Word clipboard/layout checks; restore the clipboard."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lxml import etree as E
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.word_com import dispatch_word
from app.clipboard import mathml_mime
from app.word_export import export_docx
from app.converters.core import M,NS

ROOT=Path(__file__).resolve().parents[1]
CASES=[('fence',r'\left(\frac{a}{b}\right)'),('matrix',r'x+\begin{bmatrix}1&2\\3&4\\5&6\end{bmatrix}'),('sum',r'\sum_{i=1}^n i^2'),('limit',r'\operatorname*{lim}_{n\to\infty}P(x)=1'),('slots',r'\begin{pmatrix}\placeholder{}&a\\b&\placeholder{}\end{pmatrix}')]
app=QApplication([]);clipboard=app.clipboard();previous=QMimeData()
if clipboard.mimeData():
    for fmt in clipboard.mimeData().formats():previous.setData(fmt,clipboard.mimeData().data(fmt))
word=None;doc=None;report=[]
try:
    word=dispatch_word()
    for name,source in CASES:
        for kind,font in [('native-rtf','Cambria Math'),('mathml',None)]:
            clipboard.setMimeData(mathml_mime([source],font));QTest.qWait(200)
            doc=word.Documents.Add();doc.Content.Paste();assert doc.OMaths.Count==1,(name,kind)
            root=E.fromstring(doc.Content.WordOpenXML.encode('utf-8'))
            if name in ('fence','matrix'):
                assert root.find('.//m:d',NS) is not None
                grow=[]
                for i in range(1,doc.OMaths.Item(1).Functions.Count+1):
                    try:grow.append(bool(doc.OMaths.Item(1).Functions.Item(i).Delim.Grow))
                    except Exception:pass
                assert grow and all(grow),(name,kind,grow)
            if name=='sum':
                loc=root.find('.//m:naryPr/m:limLoc',NS)
                assert loc is not None and loc.get('{'+M+'}val')=='undOvr',(name,kind)
            if name=='limit':assert root.find('.//m:limLow',NS) is not None
            if name=='slots':assert ''.join(root.itertext()).count('◻')==2
            report.append({'case':name,'format':kind,'passed':True});doc.Close(False);doc=None
    target=ROOT/'docs/最终版Word排版实测.docx';export_docx([s for _,s in CASES],target)
    doc=word.Documents.Open(str(target),ReadOnly=True,AddToRecentFiles=False);assert doc.OMaths.Count==len(CASES)
    doc.ExportAsFixedFormat(str(ROOT/'docs/最终版Word排版实测.pdf'),17)
    (ROOT/'docs/最终版Word实测.json').write_text(json.dumps({'word_version':word.Version,'cases':report,'docx_native_equations':doc.OMaths.Count},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'clipboard_cases':len(report),'docx_native_equations':doc.OMaths.Count}),flush=True)
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(previous);app.processEvents()
