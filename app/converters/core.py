"""LaTeX/MathML/Office Math conversion. Unknown structures fail explicitly."""
from pathlib import Path
import os
import re
from app.latex_source import validate_source,clean_source,TOKENS
from lxml import etree as E
from latex2mathml.converter import convert
from latex2mathml.commands import MSTYLE_SIZES,CONVERSION_MAP

# Match the custom MathJax footnotesize declaration used by the toolbar.
MSTYLE_SIZES[r'\footnotesize']=('mstyle',{'mathsize':'0.8em'})
CONVERSION_MAP[r'\footnotesize']=MSTYLE_SIZES[r'\footnotesize']

M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
NS = {'m': M}
_APP_XSL_DIR=''
_XSLT_CACHE={}

def configure_office_directory(path):
    global _APP_XSL_DIR
    _APP_XSL_DIR=path

def office_xsl(name):
    configured = os.environ.get('FORMULA_STUDIO_XSL_DIR') or _APP_XSL_DIR
    roots = [Path(configured)] if configured else []
    for env in ('ProgramFiles', 'ProgramFiles(x86)'):
        base = Path(os.environ.get(env, 'C:/Program Files')) / 'Microsoft Office'
        roots += [base / 'root/Office16', base / 'Office16', base / 'Office15', base / 'Office14']
    for root in roots:
        if (root / name).is_file(): return root / name
    raise RuntimeError('未找到 Office 转换文件，请安装 Office 或设置 FORMULA_STUDIO_XSL_DIR。')

def office_transform(name):
    """Reuse the compiled MML2OMML stylesheet instead of reparsing it per formula."""
    path=office_xsl(name)
    key=(str(path),path.stat().st_mtime_ns)
    transform=_XSLT_CACHE.get(key)
    if transform is None:
        transform=E.XSLT(E.parse(str(path)))
        _XSLT_CACHE.clear();_XSLT_CACHE[key]=transform
    return transform

def parse(xml):
    return E.fromstring(xml.encode('utf-8'), E.XMLParser(resolve_entities=False, no_network=True))

def group_matrix_fences(root):
    """Keep matrix delimiters structural for Office's MathML importer/XSL.

    latex2mathml emits the two brackets and table as siblings. Office treats
    those brackets as text runs, even when they carry stretchy attributes.
    An explicit mfenced element translates to a growing Office delimiter.
    """
    ns='http://www.w3.org/1998/Math/MathML'
    pairs={'(':')','[':']','{':'}','|':'|','‖':'‖','∥':'∥'}
    for table in list(root.iter('{'+ns+'}mtable')):
        parent=table.getparent();left=table.getprevious();right=table.getnext()
        if parent is None or left is None or right is None:continue
        if left.tag!='{'+ns+'}mo' or right.tag!='{'+ns+'}mo':continue
        opening=left.text or '';closing=right.text or ''
        if opening not in pairs or pairs[opening]!=closing:continue
        if left.get('stretchy')=='false' or right.get('stretchy')=='false':continue
        fence=E.Element('{'+ns+'}mfenced',open=opening,close=closing,separators='')
        index=parent.index(left);fence.tail=right.tail
        parent.remove(left);parent.remove(right);fence.append(table);parent.insert(index,fence)

def group_explicit_fences(root):
    ns='http://www.w3.org/1998/Math/MathML'
    for row in reversed(list(root.iter('{'+ns+'}mrow'))):
        if len(row)<3 or row.getparent() is None:continue
        left,right=row[0],row[-1]
        if any(node.tag!='{'+ns+'}mo' or node.get('fence')!='true' or node.get('stretchy')!='true' for node in (left,right)):continue
        fence=E.Element('{'+ns+'}mfenced',open=left.text or '',close=right.text or '',separators='')
        body=E.SubElement(fence,'{'+ns+'}mrow');body.extend(list(row)[1:-1])
        fence.tail=row.tail;row.getparent().replace(row,fence)

def display_limits(latex):
    operators={r'\lim',r'\sum',r'\prod',r'\coprod',r'\bigcup',r'\bigcap',r'\bigvee',r'\bigwedge',r'\bigoplus',r'\bigotimes'}
    styles=[True];parts=[];start=0
    for match in TOKENS.finditer(latex):
        token=match[0]
        if token=='{':styles.append(styles[-1])
        elif token=='}' and len(styles)>1:styles.pop()
        elif token in (r'\textstyle',r'\scriptstyle',r'\scriptscriptstyle'):styles[-1]=False
        elif token==r'\displaystyle':styles[-1]=True
        elif token in operators and styles[-1] and re.match(r'\s*[_^]',latex[match.end():]):
            parts.append(latex[start:match.end()]+r'\limits');start=match.end()
    parts.append(latex[start:]);return ''.join(parts)

def latex_to_mathml(latex):
    latex = latex.strip()
    if not latex: raise ValueError('公式不能为空')
    if len(latex) > 100000: raise ValueError('公式过长')
    validate_source(latex)
    latex=clean_source(latex)
    # MathLive empty edit slots remain editable in the source, but export as
    # visible squares rather than an unsupported editor-specific command.
    latex=re.sub(r'\\placeholder\s*\{\s*\}',lambda match:r'{\square}',latex)
    if not latex.strip():raise ValueError('公式不能为空')
    # latex2mathml does not implement the aligned environment; use its
    # equivalent two-column array so alignment markers never leak as raw '&'.
    latex=latex.replace(r'\begin{aligned}',r'\begin{array}{rl}').replace(r'\end{aligned}',r'\end{array}')
    # MathLive displays default lim conditions below the operator, while
    # latex2mathml otherwise emits msub even in block mode. Explicit placement
    # modifiers remain authoritative because they do not match this pattern.
    latex=display_limits(latex)
    # OCR and MathLive also express limit operators as \operatorname*{lim}.
    # The star requests limits below/above; inline converter defaults lose it.
    latex=re.sub(r'(\\operatorname\*\s*\{[^{}]*\})(?=\s*[_^])',lambda match:match[0]+r'\limits',latex)
    result=convert(latex)
    root=parse(result)
    arity={'mfrac':2,'mroot':2,'msub':2,'msup':2,'msubsup':3,'mover':2,'munder':2,'munderover':3}
    for node in root.iter():
        tag=E.QName(node).localname
        if tag in arity and len(node)!=arity[tag]:raise ValueError('公式参数不完整：'+tag)
        if tag in ('mi','mo','mn') and re.search(r'\\[a-zA-Z]+',node.text or ''):
            raise ValueError('转换暂不支持此命令：'+(node.text or ''))
    group_matrix_fences(root)
    group_explicit_fences(root)
    for operator in root.iter('{http://www.w3.org/1998/Math/MathML}mo'):
        under=operator.getparent().tag in {'{http://www.w3.org/1998/Math/MathML}'+name for name in ('munder','mover','munderover')}
        if operator.text=='lim' or (operator.get('movablelimits')=='true' and under):
            operator.set('mathvariant','normal')
            operator.set('movablelimits','false')
    return E.tostring(root,encoding='unicode')

def latex_to_omml(latex):
    transform = office_transform('MML2OMML.XSL')
    mathml=parse(latex_to_mathml(latex))
    from app.converters.math_size import mark_sizes,restore_sizes
    size_pattern=mark_sizes(mathml)
    for node in mathml.findall('.//{http://www.w3.org/1998/Math/MathML}mover'):
        if len(node)==2 and (node[1].text or '') in ('→','^','ˆ','~','˜','˙','¨','¯'):
            node.set('accent','true')
    result=transform(mathml)
    restore_sizes(result.getroot(),size_pattern)
    return E.tostring(result, encoding='unicode')

def omml_to_latex(xml):
    root = parse(xml)
    def child(n, name):
        x = n.find('m:' + name, NS)
        return visit(x) if x is not None else ''
    def visit(n):
        tag = E.QName(n).localname
        if tag.endswith('Pr'): return ''
        if tag == 't': return n.text or ''
        if tag == 'r':
            text=''.join(visit(c) for c in n if E.QName(c).localname!='rPr')
            style=n.find('m:rPr/m:sty',NS)
            plain=n.find('m:rPr/m:nor',NS) is not None or (style is not None and style.get('{'+M+'}val')=='p')
            if plain:
                if text in ('sin','cos','tan','cot','sec','csc','sinh','cosh','tanh','log','ln','exp','lim','max','min','det','gcd'):
                    return '\\'+text+' '
                escapes={'\\':r'\textbackslash{}','{':r'\{','}':r'\}','_':r'\_','%':r'\%','$':r'\$','#':r'\#','&':r'\&','^':r'\textasciicircum{}','~':r'\textasciitilde{}'}
                return r'\text{'+''.join(escapes.get(char,char) for char in text)+'}'
            return text
        if tag in ('oMath', 'oMathPara', 'e', 'num', 'den', 'sup', 'sub', 'deg', 'lim', 'mr'):
            return ''.join(visit(c) for c in n)
        if tag == 'f': return r'\frac{' + child(n,'num') + '}{' + child(n,'den') + '}'
        if tag in ('sSup', 'sSub', 'sSubSup'):
            out = child(n,'e')
            if len(out)>1:out='{'+out+'}'
            if tag != 'sSup': out += '_{' + child(n,'sub') + '}'
            if tag != 'sSub': out += '^{' + child(n,'sup') + '}'
            return out
        if tag == 'rad':
            deg = child(n,'deg')
            return r'\sqrt' + ('['+deg+']' if deg else '') + '{'+child(n,'e')+'}'
        if tag == 'd':
            def prop(key, default):
                el = n.find('m:dPr/m:'+key, NS)
                return el.get('{'+M+'}val', default) if el is not None else default
            a,b = prop('begChr','('),prop('endChr',')')
            esc = lambda s: '\\'+s if s in '{}' else (s or '.')
            return r'\left'+esc(a)+'|'.join(visit(c) for c in n.findall('m:e',NS))+r'\right'+esc(b)
        if tag == 'm':
            rows = [' & '.join(visit(e) for e in row.findall('m:e',NS)) for row in n.findall('m:mr',NS)]
            return r'\begin{matrix}' + r' \\ '.join(rows) + r'\end{matrix}'
        if tag == 'eqArr': return r'\begin{aligned}' + r' \\ '.join(visit(c) for c in n.findall('m:e',NS)) + r'\end{aligned}'
        if tag == 'nary':
            el = n.find('m:naryPr/m:chr',NS)
            sym = el.get('{'+M+'}val','∫') if el is not None else '∫'
            out = {'∫':r'\int','∑':r'\sum','∏':r'\prod','∬':r'\iint','∮':r'\oint'}.get(sym,sym)
            for key, mark in [('sub','_'),('sup','^')]:
                v=child(n,key)
                if v: out += mark+'{'+v+'}'
            return out+' '+child(n,'e')
        if tag == 'func': return child(n,'fName')+' '+child(n,'e')
        if tag == 'fName': return ''.join(visit(c) for c in n)
        if tag in ('limLow','limUpp'): return child(n,'e')+('_{' if tag=='limLow' else '^{')+child(n,'lim')+'}'
        if tag in ('acc','bar'):
            el=n.find('m:accPr/m:chr',NS)
            accent=el.get('{'+M+'}val','̂') if el is not None else '̂'
            command=r'\overline' if tag=='bar' else {'̂':r'\hat','⃗':r'\vec','̇':r'\dot','̈':r'\ddot','̃':r'\tilde','̅':r'\bar'}.get(accent)
            if command is None:raise ValueError('暂不支持此重音符号：'+accent)
            return command+'{'+child(n,'e')+'}'
        if tag in ('box','borderBox','groupChr'): raise ValueError('暂不支持此 OMML 结构：'+tag)
        raise ValueError('无法无损转换 OMML 结构：'+tag)
    return visit(root)
