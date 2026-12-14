import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QTextCursor
from app.ui.main import MainWindow
from app.symbols import CATEGORIES,TEMPLATE_GROUPS,EXTRA_GROUPS
from app.converters.core import latex_to_mathml

class SymbolTests(unittest.TestCase):
    def test_catalog_converts_and_has_all_categories(self):
        self.assertEqual(len(CATEGORIES),11)
        self.assertEqual(list(TEMPLATE_GROUPS),['常用公式','矩阵','初中','高中','高等数学'])
        for name,groups in {**CATEGORIES,**TEMPLATE_GROUPS}.items():
            for title,symbols in groups:
                self.assertTrue(symbols)
                for symbol in symbols:
                    with self.subTest(category=name,latex=symbol.latex):
                        self.assertFalse(any(ord(c)<32 for c in symbol.latex))
                        from lxml import etree as E
                        root=E.fromstring(latex_to_mathml(symbol.latex).encode())
                        self.assertEqual(E.QName(root).localname,'math')
    def test_category_menus_open_on_hover_and_switch(self):
        from unittest.mock import patch
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from app.ui.symbol_panel import SymbolPanel
        app=QApplication.instance() or QApplication([])
        panel=SymbolPanel();panel.show();app.processEvents()
        try:
            for tab in (0,1):
                panel.setCurrentIndex(tab);app.processEvents()
                start=0 if tab==0 else len(CATEGORIES)
                first,second=panel.category_buttons[start:start+2]
                with patch.object(first,'showMenu') as first_menu,patch.object(second,'showMenu') as second_menu:
                    QTest.mouseMove(first,first.rect().center());QTest.qWait(30)
                    first_menu.assert_called()
                    QTest.mouseMove(second,second.rect().center());QTest.qWait(30)
                    second_menu.assert_called()
                    QTest.mouseMove(panel,QPoint(1,1));QTest.qWait(30)
        finally:panel.close();app.processEvents()
    def test_quick_formulas_are_merged_without_duplicate_buttons(self):
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                self.assertFalse(hasattr(w,'quick_buttons'))
                self.assertEqual(len(w.symbol_panel.category_buttons),len(CATEGORIES)+len(TEMPLATE_GROUPS))
                for category,groups in EXTRA_GROUPS.items():
                    actual=[button.property('latex') for button in w.symbol_panel.symbol_buttons[category]]
                    self.assertEqual(len(actual),len(set(actual)),category)
                    for title,items in groups:
                        for symbol in items:self.assertIn(symbol.latex,actual,category)
                with patch.object(w,'insert_structure') as insert:
                    button=next(b for b in w.symbol_panel.symbol_buttons['根号'] if b.property('latex')==r'\sqrt{#?}')
                    button.click();insert.assert_called_once_with(r'\sqrt{#?}')
            finally:w.close()
    def test_advanced_template_click_and_matrix_layout(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                w.editor.clear()
                w.symbol_panel.symbol_buttons['高等数学'][0].click()
                self.assertEqual(w.editor.toPlainText(),r'\lim_{x\to a}f(x)=L')
                self.assertGreaterEqual(w.symbol_panel.symbol_buttons['矩阵'][0].height(),84)
                self.assertGreaterEqual(w.symbol_panel.symbol_buttons['高等数学'][0].width(),300)
            finally:w.close()
    def test_insert_at_cursor_and_undo(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                w.editor.setPlainText('ab');cursor=w.editor.textCursor();cursor.setPosition(1);w.editor.setTextCursor(cursor)
                w.insert_symbol(r'\sqrt{x}','x')
                self.assertEqual(w.editor.toPlainText(),r'a\sqrt{x}b')
                self.assertEqual(w.editor.textCursor().selectedText(),'x')
                w.editor.undo();self.assertEqual(w.editor.toPlainText(),'ab')
            finally:w.close()
    def test_wrap_selection_and_click_grid(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=MainWindow(Path(d))
            try:
                w.editor.setPlainText('a+b');w.editor.selectAll()
                w.insert_symbol(r'\frac{a}{b}','a')
                self.assertEqual(w.editor.toPlainText(),r'\frac{a+b}{b}')
                w.editor.clear()
                button=w.symbol_panel.symbol_buttons['根号'][0]
                button.click()
                self.assertEqual(w.editor.toPlainText(),r'\sqrt{x}')
            finally:w.close()
