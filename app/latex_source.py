"""Source boundaries and structural checks shared by copy and export."""
import re

TOKENS=re.compile(r'\\(?:begin|end)\{([^{}]+)\}|\\(?:[a-zA-Z]+|[\s\S])|[{}]')

def uncomment(line):
    for match in re.finditer(r'\\(?:[a-zA-Z]+|.)|%',line):
        if match[0]=='%':return line[:match.start()]
    return line

def clean_source(text):
    return '\n'.join(uncomment(line) for line in text.splitlines())

def validate_source(text):
    braces=0;environments=[]
    for match in TOKENS.finditer(clean_source(text)):
        token=match[0]
        if token.startswith(r'\begin{'):environments.append(match[1])
        elif token.startswith(r'\end{'):
            if not environments or environments.pop()!=match[1]:
                raise ValueError('公式环境的 begin/end 不匹配，请检查环境名称')
        elif token=='{':braces+=1
        elif token=='}':
            braces-=1
            if braces<0:raise ValueError('多余的右花括号 }；\\{ 是显示花括号，分组请使用 {…}')
    if braces:raise ValueError('公式缺少右花括号 }')
    if environments:raise ValueError('公式环境缺少 end：'+environments[-1])

def source_blocks(text):
    """Top-level lines are formulas; preserve groups/environments/display fences."""
    blocks=[];lines=[];braces=0;depth=0;fence=None
    pairs={'$$':'$$',r'\[':r'\]',r'\(':r'\)','$':'$'}
    for raw in text.splitlines():
        line=uncomment(raw)
        if not line.strip() and not lines:continue
        stripped=line.strip()
        opening=not lines and stripped in pairs
        if opening:fence=pairs[stripped]
        closing=not opening and fence is not None and stripped==fence
        lines.append(line)
        for match in TOKENS.finditer(line):
            token=match[0]
            if token.startswith(r'\begin{'):depth+=1
            elif token.startswith(r'\end{'):depth-=1
            elif token=='{':braces+=1
            elif token=='}':braces-=1
        if closing:fence=None
        if (depth==0 and braces==0 and fence is None) or depth<0 or braces<0:
            blocks.append('\n'.join(lines).strip());lines=[];depth=0;braces=0
    if lines:blocks.append('\n'.join(lines).strip())
    result=[]
    for value in blocks:
        for left,right in [('$$','$$'),(r'\[',r'\]'),(r'\(',r'\)'),('$','$')]:
            if value.startswith(left) and value.endswith(right) and len(value)>=len(left)+len(right):
                value=value[len(left):-len(right)].strip();break
        if value:result.append(value)
    return result

def displaylines_parts(value):
    """Split a \\displaylines{...} wrapper back into its top-level formulas.

    Returns None when the value is not a displaylines wrapper, so callers can
    keep plain multi-line sources untouched.
    """
    if not value.startswith(r'\displaylines{') or not value.endswith('}'):return None
    body=value[len(r'\displaylines{'):-1];depth=0;env=0;parts=[];start=0;i=0
    while i<len(body):
        if body.startswith(r'\begin{',i):env+=1
        elif body.startswith(r'\end{',i):env-=1
        if body.startswith('\\\\',i) and depth==0 and env==0:
            parts.append(body[start:i]);i+=2;start=i;continue
        if body[i]=='{' and (i==0 or body[i-1]!='\\'):depth+=1
        elif body[i]=='}' and (i==0 or body[i-1]!='\\'):depth-=1
        i+=1
    parts.append(body[start:])
    return parts
