"""Office Math RTF preserves math fonts when pasting into Word."""
from app.converters.core import latex_to_omml,parse,M,NS

def escape(text):
    out=[]
    encoded=text.encode('utf-16-le')
    for i in range(0,len(encoded),2):
        c=int.from_bytes(encoded[i:i+2],'little')
        if c in (92,123,125):out.append('\\'+chr(c))
        elif 32<=c<127:out.append(chr(c))
        else:out.append('\\u'+str(c if c<32768 else c-65536)+'?')
    return ''.join(out)

def math_rtf(formulas,font):
    def visit(node):
        tag=node.tag.split('}')[-1]
        if not node.tag.startswith('{'+M+'}'):return ''
        if tag=='r':
            style=node.find('m:rPr/m:sty',NS)
            value=style.get('{'+M+'}val') if style is not None else 'i'
            if node.find('m:rPr/m:nor',NS) is not None:value='p'
            scr=node.find('m:rPr/m:scr',NS)
            script=scr.get('{'+M+'}val','roman') if scr is not None else 'roman'
            number={'roman':0,'script':1,'fraktur':2,'double-struck':3,'sans-serif':4,'monospace':5}.get(script)
            if number is None:raise ValueError('无法保留此数学字母样式：'+script)
            w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
            sz=node.find('{'+w+'}rPr/{'+w+'}sz')
            size='\\fs'+sz.get('{'+w+'}val') if sz is not None else ''
            return '{\\mr\\f0'+size+'\\mscr'+str(number)+'\\msty'+str({'p':0,'b':1,'i':2,'bi':3}.get(value,2))+' '+''.join(escape(t.text or '') for t in node.findall('m:t',NS))+'}'
        if tag in ('rPr','t'):return ''
        if tag=='ctrlPr':return '{\\mctrlPr\\f0 }'
        value=node.get('{'+M+'}val')
        if value is not None:
            if tag in ('grow','degHide','subHide','supHide','transp','show','zeroAsc','zeroDesc','zeroWid','strikeH','strikeV','noBreak','opEmu','diff','plcHide','aln'):
                value='on' if value in ('1','true','on') else 'off'
            elif value.lstrip('-').isdigit():return '{\\m'+tag+value+'}'
            return '{\\m'+tag+' '+escape(value)+'}'
        star='\\*' if tag in ('oMath','oMathPara') else ''
        return '{'+star+'\\m'+tag+' '+''.join(visit(c) for c in node)+'}'
    body='\\par\n'.join('{\\mmath'+visit(parse(latex_to_omml(tex)))+'}' for tex in formulas)
    return ('{\\rtf1\\ansi\\deff0\\uc1{\\fonttbl{\\f0\\fnil '+escape(font)+';}}{\\mmathPr\\mmathFont0}\\f0\\fs24 '+body+'}').encode('ascii')
