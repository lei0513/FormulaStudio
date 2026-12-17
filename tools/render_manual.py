"""Print the shipped offline HTML manual using Qt's actual PDF engine."""
import os,sys
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QUrl,QTimer
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtGui import QPageLayout,QPageSize
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from app import __version__
target=root/'docs'/f'FormulaStudio-{__version__}-使用说明书.pdf'
target.parent.mkdir(parents=True,exist_ok=True)
app=QApplication([]);view=QWebEngineView();result={'ok':False}
def loaded(ok):
    if not ok:app.quit();return
    QTimer.singleShot(300,lambda:view.page().printToPdf(str(target),QPageLayout(QPageSize(QPageSize.A4),QPageLayout.Portrait,__import__('PySide6').QtCore.QMarginsF(17,17,17,17))))
def finished(path,ok):result['ok']=ok;view.close();app.quit()
view.loadFinished.connect(loaded);view.page().pdfPrintingFinished.connect(finished)
view.setUrl(QUrl.fromLocalFile(str(root/'assets/help/index.html')));QTimer.singleShot(120000,app.quit);app.exec()
assert result['ok'],'Manual PDF generation failed'
print(target)
