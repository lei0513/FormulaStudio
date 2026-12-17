import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
import json
from pathlib import Path
from PySide6.QtCore import QEventLoop,QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView

class PreviewTests(unittest.TestCase):
    def test_concurrent_preview_and_exports_keep_their_own_source(self):
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();loop=QEventLoop();result={}
        def poll():
            def received(value):
                if value:result.update(json.loads(value));loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript('JSON.stringify(window.concurrentProbe)',received)
        def loaded(ok):
            if not ok:loop.quit();return
            view.page().runJavaScript('''(async()=>{
                await Promise.all([renderFormula(Array(15).fill('a=1').join('\\n')),renderFormula('z=9')]);
                const latest=exportSvg();
                await Promise.all([exportCurrent('x=1','.svg','first'),renderFormula('z=9'),exportCurrent('y=2','.svg','second')]);
                await renderFormula('\\\\unknown{x}');
                window.concurrentProbe={latest,first:window.exports.first.value,second:window.exports.second.value,error:document.getElementById('error').textContent};
            })()''');QTimer.singleShot(100,poll)
        view.loadFinished.connect(loaded);view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(30000,loop.quit);loop.exec()
        try:
            self.assertIn('data-c="39"',result.get('latest',''))
            self.assertNotIn('data-c="31"',result['latest'])
            self.assertIn('data-c="31"',result['first'])
            self.assertNotIn('data-c="32"',result['first'])
            self.assertIn('data-c="32"',result['second'])
            self.assertTrue(result['error'])
        finally:view.close();view.deleteLater();app.processEvents()
    def test_bad_brace_has_location_and_does_not_hide_valid_row(self):
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();loop=QEventLoop();result={}
        source=r'\frac{a}{b}'+'\n\n'+r'\{\Large lim_{x\to\infty}}'+'\n\nx=3'
        def poll():
            def received(value):
                state=json.loads(value) if value else {}
                if state.get('done'):result.update(state);loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript('JSON.stringify({done:window.checked,error:document.getElementById("error").textContent,fraction:!!document.querySelector("#formula [data-mml-node=mfrac]"),last:[...document.querySelectorAll("#formula path")].some(p=>p.getAttribute("data-c")==="33"),svg:exportSvg()})',received)
        def loaded(ok):
            if not ok:loop.quit();return
            view.page().runJavaScript('renderFormula('+json.dumps(source)+').then(()=>window.checked=true)');QTimer.singleShot(100,poll)
        view.loadFinished.connect(loaded);view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(30000,loop.quit);loop.exec()
        try:
            self.assertTrue(result.get('fraction'))
            self.assertTrue(result.get('last'))
            self.assertIn('第 2 条公式',result['error'])
            self.assertIn('第 3 行',result['error'])
            self.assertIn('右花括号',result['error'])
            self.assertEqual(result['svg'],'')
        finally:view.close();view.deleteLater();app.processEvents()
    def test_size_declarations_change_preview_height(self):
        from app.text_sizes import SIZES
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();loop=QEventLoop();result={}
        def poll():
            def received(value):
                if value:result.update(json.loads(value));loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript('JSON.stringify(window.sizeProbe)',received)
        def loaded(ok):
            if not ok:loop.quit();return
            values=['{\\'+command+' x}' for _,command,_ in SIZES]
            empty=''.join('\\'+command+'{ }' for _,command,_ in SIZES)
            view.page().runJavaScript('(async()=>{let heights=[];for(const text of '+json.dumps(values)+'){await renderFormula(text);heights.push(document.querySelector("#formula svg").getBoundingClientRect().height)}await renderFormula('+json.dumps(empty)+');window.sizeProbe={heights,emptyPaths:document.querySelectorAll("#formula path").length};})()')
            QTimer.singleShot(100,poll)
        view.loadFinished.connect(loaded);view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(30000,loop.quit);loop.exec()
        try:
            heights=result.get('heights',[]);self.assertEqual(len(heights),9)
            self.assertTrue(all(a<b for a,b in zip(heights,heights[1:])),heights)
            self.assertEqual(result['emptyPaths'],0)
        finally:view.close();view.deleteLater();app.processEvents()
    def test_all_symbol_thumbnails_render_without_changing_preview(self):
        from app.symbols import CATEGORIES,TEMPLATE_GROUPS
        formulas=[s.latex for groups in {**CATEGORIES,**TEMPLATE_GROUPS}.values() for title,items in groups for s in items]
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();loop=QEventLoop();result={}
        def poll():
            def received(value):
                state=json.loads(value) if value else {}
                if state.get('items') is not None:result.update(state);loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript('JSON.stringify({items:window.symbolPaletteJobs?.all,preview:exportSvg()})',received)
        def loaded(ok):
            if not ok:loop.quit();return
            view.page().runJavaScript('renderFormula("x").then(()=>renderSymbolPalette('+json.dumps(formulas)+',"all"))')
            QTimer.singleShot(100,poll)
        view.loadFinished.connect(loaded);view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(45000,loop.quit);loop.exec()
        try:
            self.assertEqual(len(result.get('items',[])),len(formulas))
            failures=[(tex,item.get('error')) for tex,item in zip(formulas,result['items']) if not item.get('svg')]
            self.assertEqual(failures,[])
            from lxml import etree as E
            ns={'s':'http://www.w3.org/2000/svg'}
            for tex,item in zip(formulas,result['items']):
                if tex.startswith((r'\begin{vmatrix}',r'\begin{Vmatrix}')):
                    root=E.fromstring(item['svg'].encode())
                    self.assertEqual(len(root.findall('.//s:rect',ns)),4 if 'Vmatrix' in tex else 2)
            self.assertIn('data-c="1D465"',result['preview'])
        finally:view.close();view.deleteLater();app.processEvents()
    def test_three_input_lines_render_vertically_and_export_together(self):
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();view.resize(1000,500)
        loop=QEventLoop();result={}
        source='x=1\n\nx=2\n\nx=3'
        def poll():
            def received(value):
                state=json.loads(value) if value else {}
                if state.get('ready'):
                    result.update(state);loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript("JSON.stringify({ready:window.exports?.rows,svg:exportSvg(),rows:[...document.querySelectorAll('#formula svg g[data-mml-node=\"mtr\"]')].map(n=>n.getBoundingClientRect().top),groups:typeof splitFormulas==='function'?splitFormulas('x=1\\nx=2\\nx=3').length:0,matrix:typeof splitFormulas==='function'?splitFormulas('\\\\begin{matrix}a&b\\n c&d\\\\end{matrix}').length:0})",received)
        def loaded(ok):
            if not ok:loop.quit();return
            view.page().runJavaScript('exportCurrent('+json.dumps(source)+',".svg","rows")')
            QTimer.singleShot(200,poll)
        view.loadFinished.connect(loaded)
        view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(30000,loop.quit);loop.exec()
        try:
            self.assertEqual(len(result.get('rows',[])),3)
            self.assertLess(result['rows'][0],result['rows'][1])
            self.assertLess(result['rows'][1],result['rows'][2])
            self.assertEqual(result['groups'],3)
            self.assertEqual(result['matrix'],1)
            self.assertIn('data-c="31"',result['svg'])
            self.assertIn('data-c="32"',result['svg'])
            self.assertIn('data-c="33"',result['svg'])
        finally:view.close();view.deleteLater();app.processEvents()
    def test_offline_mathjax_and_image_exports(self):
        app=QApplication.instance() or QApplication([])
        view=QWebEngineView();loop=QEventLoop();result={}
        def poll():
            def received(value):
                value=json.loads(value) if value else {}
                if value and value.get('png'):
                    result.update(value);loop.quit()
                else:QTimer.singleShot(100,poll)
            view.page().runJavaScript("JSON.stringify({svg:exportSvg(),png:window.exports?.test?.value})",received)
        def loaded(ok):
            if not ok:loop.quit();return
            view.page().runJavaScript("renderFormula('x').then(()=>exportCurrent('y','.png','test'))")
            QTimer.singleShot(200,poll)
        view.loadFinished.connect(loaded)
        view.setUrl(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'assets/preview.html')))
        QTimer.singleShot(30000,loop.quit);loop.exec()
        self.assertIn('<svg',result.get('svg',''))
        self.assertTrue(result.get('png','').startswith('data:image/png;base64,'))
        self.assertIn('data-c="1D466"',result['svg'])
        self.assertNotIn('data-c="1D465"',result['svg'])
        view.close();view.deleteLater();app.processEvents()
