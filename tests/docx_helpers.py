from zipfile import ZipFile
from lxml import etree as E
from app.converters.core import parse,NS,omml_to_latex

def extract_docx(path):
    with ZipFile(path) as z:
        root=parse(z.read("word/document.xml").decode("utf-8"))
        return [{"latex":omml_to_latex(E.tostring(node,encoding="unicode"))} for node in root.findall(".//m:oMath",NS)]
