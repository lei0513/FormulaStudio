"""Extract editable formula content from the recognition result box."""
from app.latex_source import source_blocks,validate_source

def formula_blocks(text):
    blocks=source_blocks(text)
    for block in blocks:validate_source(block)
    if not blocks:raise ValueError('没有可导出的公式，请先识别或输入 LaTeX 公式')
    return blocks
