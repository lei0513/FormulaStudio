"""Check under-limit layout in real Word paste and save a rendered specimen."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lxml import etree as E
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QMimeData
from PySide6.QtTest import QTest
from app.word_com import dispatch_word
from app.clipboard import mathml_mime
from app.converters.core import NS,M

ROOT=Path(__file__).resolve().parents[1]
SOURCE=r"f'(x)=\lim_{\Delta x\to0}\frac{f(x+\Delta x)-f(x)}{\Delta x}"
OCR_SOURCE=r'\operatorname*{lim}_{n\rightarrow\infty}P\left(\frac{X_n-\mu}{\sigma/\sqrt{n}}\leq z\right)=\Phi(z)'
app=QApplication([]);clipboard=app.clipboard();previous=QMimeData()
if clipboard.mimeData():
    for fmt in clipboard.mimeData().formats():previous.setData(fmt,clipboard.mimeData().data(fmt))
word=None;doc=None;report=[]
try:
    word=dispatch_word()
    for name,source,condition in [('lim',SOURCE,'Δx→0'),('operatorname-star',OCR_SOURCE,'n→∞')]:
        for kind,font in [('native-rtf','Cambria Math'),('mathml',None)]:
            clipboard.setMimeData(mathml_mime([source],font));QTest.qWait(300)
            doc=word.Documents.Add();doc.Content.Paste()
            root=E.fromstring(doc.Content.WordOpenXML.encode('utf-8'))
            limit=root.find('.//m:limLow',NS)
            assert limit is not None,(name,kind)
            assert ''.join(limit.find('m:e',NS).itertext())=='lim',kind
            assert ''.join(limit.find('m:lim',NS).itertext())==condition,kind
            style=limit.find('m:e/m:r/m:rPr/m:sty',NS)
            assert style is not None and style.get('{'+M+'}val')=='p',kind
            assert doc.OMaths.Count==1
            report.append({'source':name,'format':kind,'native_equations':doc.OMaths.Count,'limit_position':'below','operator_style':'upright'})
            if kind=='native-rtf':
                prefix='第2版V2.0.9-识别lim' if name=='operatorname-star' else '第2版修正-lim条件'
                doc.SaveAs2(str(ROOT/'docs'/(prefix+'.docx')),FileFormat=16,AddToRecentFiles=False)
                doc.ExportAsFixedFormat(str(ROOT/'docs'/(prefix+'.pdf')),17)
            doc.Close(False);doc=None
    (ROOT/'docs/第2版修正-lim实测.json').write_text(json.dumps({'word_version':word.Version,'cases':report},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
    clipboard.setMimeData(previous);app.processEvents()
