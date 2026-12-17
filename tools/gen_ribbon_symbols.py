#!/usr/bin/env python3
"""生成 Word 加载项 Ribbon 的「符号」「模板」两个组。

数据来自 app.symbols（CATEGORIES 常用输入 + TEMPLATE_GROUPS 公式模板），
并按 SymbolPanel 的逻辑把 EXTRA_GROUPS（可填写模板）合并进去，
写入 addin/FormulaStudio.WordAddin/Ribbon/FormulaStudioRibbon.xml 的“工具”组之前。

每个符号按钮用 tag 属性携带要插入的 LaTeX（#@/#? 占位符替换成 \\square 空框），
由加载项的 OnInsertSymbol 回调读取 tag 后插入到 Word 光标处。

用法：.venv\\Scripts\\python.exe tools\\gen_ribbon_symbols.py
"""
import html
import itertools
import re
import sys
import xml.dom.minidom as minidom
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.symbols import CATEGORIES, TEMPLATE_GROUPS, EXTRA_GROUPS

HEADINGS = ['＋/÷', '↑/↓', '√x', 'a/b · d/dt', 'xᵃ/xₐ', '∑/∏', 'lim/log', 'sin/cos', 'α/β', 'â/ä', '∞/∠']
TEMPLATE_HEADINGS = {'常用公式': 'x+y=z', '矩阵': '|a b|', '初中': 'a²+b²=c²', '高中': 'limₓ→ₐ', '高等数学': 'Av=λv'}

XML_FILE = Path('addin/FormulaStudio.WordAddin/Ribbon/FormulaStudioRibbon.xml')
GROUP_IDS = ('FormulaStudio.GroupSymbols', 'FormulaStudio.GroupTemplates')


def esc(text):
    return html.escape(text, quote=True)


def clean_latex(latex):
    # Word 插入没有“当前内容/空位”的光标语义，统一换成可编辑空框
    return latex.replace('#@', r'\square').replace('#?', r'\square')


def button_xml(cid, symbol):
    return ('<button id="FormulaStudio.Sym%d" label="%s" tag="%s" onAction="OnInsertSymbol" />'
            % (cid, esc(symbol.label), esc(clean_latex(symbol.latex))))


def build_group(group_id, group_label, catalog, headings, template_headings, counter):
    menus = []
    for i, (category, groups) in enumerate(catalog.items()):
        groups = list(groups)
        existing = {s.latex for _, items in groups for s in items}
        for sub, items in EXTRA_GROUPS.get(category, []):
            items = [s for s in items if s.latex not in existing]
            if items:
                groups.append((sub, items))
                existing.update(s.latex for s in items)
        heading = template_headings.get(category, '') if template_headings else headings[i]
        tip = ('%s · %s' % (heading, category)) if heading else category
        body = []
        if len(groups) == 1:
            body = [button_xml(next(counter), s) for s in groups[0][1]]
        else:
            for sub, items in groups:
                sub_buttons = ''.join(button_xml(next(counter), s) for s in items)
                body.append('<menu id="FormulaStudio.Menu%d" label="%s" itemSize="normal">%s</menu>'
                            % (next(counter), esc(sub), sub_buttons))
        menus.append('<menu id="FormulaStudio.Menu%d" label="%s" screentip="%s" itemSize="normal">%s</menu>'
                     % (next(counter), esc(category), esc(tip), ''.join(body)))
    return '<group id="%s" label="%s">%s</group>' % (group_id, esc(group_label), ''.join(menus))


def strip_generated_groups(text):
    for gid in GROUP_IDS:
        text = re.sub(r'[ \t]*<group id="%s"[^\n]*\n?' % re.escape(gid), '', text)
    return text


def main():
    counter = itertools.count(1)
    sym_group = build_group('FormulaStudio.GroupSymbols', '符号', CATEGORIES, HEADINGS, None, counter)
    tpl_group = build_group('FormulaStudio.GroupTemplates', '模板', TEMPLATE_GROUPS, None, TEMPLATE_HEADINGS, counter)

    text = strip_generated_groups(XML_FILE.read_text(encoding='utf-8'))
    marker = '        <group id="FormulaStudio.GroupTools" label="工具">'
    if marker not in text:
        print('找不到工具组插入点', file=sys.stderr)
        return 1
    snippet = '        ' + sym_group + '\n        ' + tpl_group + '\n'
    text = text.replace(marker, snippet + marker, 1)

    # 校验：必须良构且控件 id 全局唯一，否则 Office 会静默丢弃整个自定义功能区。
    doc = minidom.parseString(text)
    ids = [e.getAttribute('id') for e in doc.getElementsByTagName('*') if e.getAttribute('id')]
    dups = {k: v for k, v in Counter(ids).items() if v > 1}
    if dups:
        print('生成结果存在重复 id，已中止：', list(dups.items())[:10], file=sys.stderr)
        return 1

    XML_FILE.write_text(text, encoding='utf-8')
    print('已写入', XML_FILE, '；控件 id 总数', len(ids), '，无重复')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
