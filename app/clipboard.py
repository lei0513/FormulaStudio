"""Publish MathML source and Windows native MathML clipboard formats."""
from lxml import etree as E
from PySide6.QtCore import QMimeData,QByteArray
from app.converters.core import latex_to_mathml,parse

def mathml_document(formulas,font=None):
    if not formulas:raise ValueError('没有可复制的公式')
    documents=[latex_to_mathml(value) for value in formulas]
    if font:
        styled=[]
        for document in documents:
            root=parse(document);root.set('mathfamily',font);root.set('fontfamily',font)
            styled.append(E.tostring(root,encoding='unicode'))
        documents=styled
    if len(documents)==1:source=documents[0]
    else:
        ns='http://www.w3.org/1998/Math/MathML'
        root=E.Element('{'+ns+'}math',nsmap={None:ns},display='block')
        if font:root.set('mathfamily',font);root.set('fontfamily',font)
        table=E.SubElement(root,'{'+ns+'}mtable')
        for document in documents:
            cell=E.SubElement(E.SubElement(table,'{'+ns+'}mtr'),'{'+ns+'}mtd')
            for child in parse(document):cell.append(child)
        source=E.tostring(root,encoding='unicode')
    return source

def mathml_mime(formulas,font=None):
    source=mathml_document(formulas,font)
    mime=QMimeData()
    mime.setText(source)
    mime.setData('application/mathml+xml',QByteArray(source.encode('utf-8')))
    for name in ('MathML','MathML Presentation'):
        mime.setData('application/x-qt-windows-mime;value="'+name+'"',QByteArray(source.encode('utf-8')+b'\0'))
    if font:
        from app.math_rtf import math_rtf
        rtf=QByteArray(math_rtf(formulas,font))
        mime.setData('text/rtf',rtf)
        mime.setData('application/x-qt-windows-mime;value="Rich Text Format"',rtf)
    # Do not advertise HTML: Word 2013 prefers it over MathML source and pastes
    # an empty/non-equation result. Plain MathML is imported as Office Math.
    return mime
