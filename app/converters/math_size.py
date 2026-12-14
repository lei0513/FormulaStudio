"""Keep MathML size scopes across Office's XSLT, which ignores mathsize."""
from copy import deepcopy
import re
import uuid
from lxml import etree as E

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M='http://schemas.openxmlformats.org/officeDocument/2006/math'
ML='http://www.w3.org/1998/Math/MathML'

def mark_sizes(mathml):
    prefix='FSZ'+uuid.uuid4().hex
    pattern=re.compile(prefix+r'(BEGIN(\d+)|END)ZZ')
    for node in list(mathml.iter('{'+ML+'}mstyle')):
        value=node.get('mathsize')
        if not value:continue
        match=re.fullmatch(r'([\d.]+)(em|pt|%)',value)
        if not match:raise ValueError('不支持的公式字号：'+value)
        number=float(match[1]);unit=match[2]
        points=number*12 if unit=='em' else number*12/100 if unit=='%' else number
        parent=node.getparent();index=parent.index(node)
        for pos,text in [(index,prefix+'BEGIN'+str(max(1,round(points*2)))+'ZZ'),(index+2,prefix+'ENDZZ')]:
            marker=E.Element('{'+ML+'}mtext');marker.text=text;parent.insert(pos,marker)
    return pattern

def restore_sizes(root,pattern):
    stack=[]
    for run in list(root.iter('{'+M+'}r')):
        text=''.join(t.text or '' for t in run.findall('{'+M+'}t'))
        matches=list(pattern.finditer(text))
        def apply(node):
            if not stack:return
            pr=node.find('{'+W+'}rPr')
            if pr is None:
                pr=E.Element('{'+W+'}rPr');node.insert(1 if node.find('{'+M+'}rPr') is not None else 0,pr)
            for tag in ('sz','szCs'):
                size=E.SubElement(pr,'{'+W+'}'+tag);size.set('{'+W+'}val',str(stack[-1]))
        if not matches:apply(run);continue
        parent=run.getparent();index=parent.index(run);start=0
        def emit(value):
            nonlocal index
            if not value:return
            node=deepcopy(run)
            for t in node.findall('{'+M+'}t'):node.remove(t)
            E.SubElement(node,'{'+M+'}t').text=value;apply(node);parent.insert(index,node);index+=1
        for match in matches:
            emit(text[start:match.start()])
            if match[2] is not None:stack.append(int(match[2]))
            elif stack:stack.pop()
            else:raise ValueError('公式字号范围无效')
            start=match.end()
        emit(text[start:]);parent.remove(run)
    if stack:raise ValueError('公式字号范围不完整')
