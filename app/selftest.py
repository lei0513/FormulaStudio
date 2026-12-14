"""Embedded application smoke test used on the actual frozen executable."""
import json,time,tempfile
from pathlib import Path
from app.runtime import resource_root,default_model_dir
from app.diagnostics import compatibility_report

def run(output,ocr=False,word=False,cuda=False):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    from app.ui.main import MainWindow
    from app.converters.core import latex_to_omml,parse,NS
    from app.clipboard import mathml_mime
    app=QApplication.instance() or QApplication([])
    isolated=tempfile.TemporaryDirectory(prefix='formula-studio-selftest-')
    report=compatibility_report();window=MainWindow(Path(isolated.name));window.show()
    def wait(predicate,seconds=40):
        deadline=time.monotonic()+seconds
        while not predicate() and time.monotonic()<deadline:QTest.qWait(50)
        if not predicate():raise RuntimeError('界面自测等待超时')
    previous=None
    try:
        wait(lambda:window.visual.ready and window.preview_ready and window.ocr_preview.ready and window.ocr_preview.editor.ready)
        report['model']='pix2text'
        source=r'\frac{a}{b}'
        window.editor.setPlainText(source);wait(lambda:not window.source_timer.isActive())
        value=[];window.visual.snapshot(value.append);wait(lambda:bool(value));assert 'frac' in value[0]
        report['visual_editor']=True
        window.show_ocr_result(r'\sqrt{x}');wait(lambda:window.ocr_preview.rendered_source==r'\sqrt{x}')
        window.ocr_preview.editor.command('selectAll');window.ocr_preview.editor.insert('z=8');wait(lambda:'z=8' in window.ocr_result.toPlainText())
        report['ocr_editor_sync']=True
        for s in [r'\left(\frac{a}{b}\right)',r'\operatorname*{lim}_{n\to\infty}f(n)']:
            root=parse(latex_to_omml(s));assert root.find('.//m:d' if 'left' in s else './/m:limLow',NS) is not None
        report['office_conversion']=True
        if ocr:
            from app.ocr import service
            from PIL import Image
            device='cuda' if cuda else 'cpu'
            service.clear_notices()
            started=time.monotonic();text=service.recognize(Image.open(resource_root()/'assets/ocr-smoke.png'),device,str(default_model_dir()))
            entry={'latex':text,'seconds':round(time.monotonic()-started,2),'device':device}
            if cuda:
                entry['providers']=next((value[1].get_providers() for key,value in service._CACHE.items() if key[0]=='cuda'),None)
                entry['notices']=service.pop_notices()
            report['ocr']={'pix2text':entry}
        if word:
            from PySide6.QtCore import QMimeData
            from app.word_com import dispatch_word
            previous=QMimeData();current=app.clipboard().mimeData()
            if current:
                for fmt in current.formats():previous.setData(fmt,current.data(fmt))
            office=None;document=None
            try:
                office=dispatch_word()
                for attempt in range(20):
                    try:
                        document=office.Documents.Add();break
                    except Exception:
                        if attempt==19:raise
                        QTest.qWait(750)
                app.clipboard().setMimeData(mathml_mime([r'\operatorname*{lim}_{n\to\infty}f(n)'],'Cambria Math'));QTest.qWait(300);document.Content.Paste()
                assert document.OMaths.Count==1;assert 'limLow' in document.Content.WordOpenXML
                report['word']={'version':office.Version,'native_equations':document.OMaths.Count,'under_limit':True}
            finally:
                if document is not None:document.Close(False)
                if office is not None:office.Quit()
        report['passed']=True
    except Exception as exc:
        import traceback
        report['passed']=False;report['error']=str(exc);report['traceback']=traceback.format_exc()
    finally:
        if previous is not None:app.clipboard().setMimeData(previous)
        window.close();app.processEvents();isolated.cleanup()
        target=Path(output);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report.get('passed') else 1
