from lxml import etree as E
from docx import Document
from app.converters.core import latex_to_omml,M,NS,parse

def font_omml(latex,font):
    math=parse(latex_to_omml(latex))
    w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    for run in math.findall('.//m:r',NS):
        pr=run.find('{'+w+'}rPr')
        if pr is None:
            pr=E.Element('{'+w+'}rPr');run.insert(1 if run.find('m:rPr',NS) is not None else 0,pr)
        fonts=E.Element('{'+w+'}rFonts');pr.insert(0,fonts)
        for key in ('ascii','hAnsi','cs','eastAsia'):fonts.set('{'+w+'}'+key,font)
    return E.tostring(math,encoding='unicode')

def omml_document(formulas,font='Cambria Math'):
    nodes=[parse(font_omml(latex,font)) for latex in formulas]
    if not nodes:raise ValueError('没有可导出的公式')
    if len(nodes)==1:return E.tostring(nodes[0],encoding='unicode')
    root=E.Element('{'+M+'}oMathPara',nsmap={'m':M})
    for node in nodes:root.append(node)
    return E.tostring(root,encoding='unicode')

def export_docx(formulas, path, font='Cambria Math'):
    doc = Document()
    for latex in formulas:
        p = doc.add_paragraph()
        p._p.append(parse(font_omml(latex,font)))
    for node in doc.settings.element.findall('.//m:mathFont', NS):
        node.set('{'+M+'}val', font)
    mathpr=doc.settings.element.find('m:mathPr',NS)
    if mathpr is None: mathpr=E.SubElement(doc.settings.element,'{'+M+'}mathPr')
    mf=mathpr.find('m:mathFont',NS)
    if mf is None: mf=E.SubElement(mathpr,'{'+M+'}mathFont')
    mf.set('{'+M+'}val',font)
    doc.save(str(path))
