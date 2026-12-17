import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.word_export import export_docx
from app.word_com import dispatch_word

root=Path(__file__).resolve().parents[1]
target=root/'docs/word-compatibility.docx'
export_docx([r'\frac{1}{2}',r'x^{2}+y^{2}=z^{2}',r'\begin{pmatrix}a&b\\c&d\end{pmatrix}',r'\vec{x}'],target)
word=None;doc=None
try:
    word=dispatch_word()
    doc=word.Documents.Open(str(target),ReadOnly=True,AddToRecentFiles=False)
    result={'word_version':word.Version,'native_equations':doc.OMaths.Count}
    assert doc.OMaths.Count==4,result
    print(json.dumps(result))
finally:
    if doc is not None:doc.Close(False)
    if word is not None:word.Quit()
