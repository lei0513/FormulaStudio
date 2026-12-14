"""Offline rendered OCR result beside its source image."""
import json
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QUrl,Signal
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSizePolicy,QScrollBar
from PySide6.QtWebEngineWidgets import QWebEngineView
from app.latex_source import source_blocks
from app.ui.visual_editor import VisualEditor
from app.runtime import resource_root

def editor_source(value):
    if not value.startswith(r'\displaylines{') or not value.endswith('}'):return value
    import re
    body=value[len(r'\displaylines{'):-1];depth=0;env=0;parts=[];start=0
    for match in re.finditer(r'\\(?:begin|end)\{[^{}]+\}|\\[a-zA-Z]+|\\.|[{}]',body):
        token=match[0]
        if token.startswith(r'\begin{'):env+=1
        elif token.startswith(r'\end{'):env-=1
        elif token=='{':depth+=1
        elif token=='}':depth-=1
        elif token=='\\\\' and not depth and not env:
            parts.append(body[start:match.start()]);start=match.end()
    parts.append(body[start:]);return '\n\n'.join(part.strip() for part in parts)

class ComparisonImageLabel(QLabel):
    def __init__(self,text):
        super().__init__(text);self._source=None
        self.setAlignment(Qt.AlignCenter);self.setMinimumSize(120,180)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
    def setPixmap(self,pixmap):
        self._source=pixmap;self._rescale()
    def resizeEvent(self,event):
        super().resizeEvent(event);self._rescale()
    def _rescale(self):
        if self._source is not None:
            super().setPixmap(self._source.scaled(self.contentsRect().size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

class OcrFormulaPreview(QWidget):
    sourceEdited=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.ready=False;self.stopped=False;self.rendered_source=None;self._source='';self._revision=0;self._needs_sync=True
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();layout.addLayout(row);row.addWidget(QLabel('识别公式（可直接编辑）'))
        row.addStretch();refresh=QPushButton('刷新公式');refresh.clicked.connect(self.render);row.addWidget(refresh)
        self.editor=VisualEditor(self);self.editor.setMinimumSize(180,180);layout.addWidget(self.editor,1)
        self.horizontal_scroll=QScrollBar(Qt.Horizontal,self);self.horizontal_scroll.setToolTip('左右拖动，查看较长公式')
        self.horizontal_scroll.setSingleStep(24)
        self.horizontal_scroll.valueChanged.connect(self.editor.scroll_to);layout.addWidget(self.horizontal_scroll)
        self.scroll_timer=QTimer(self);self.scroll_timer.setInterval(150);self.scroll_timer.timeout.connect(self._update_scroll);self.scroll_timer.start()
        self.editor.latexChanged.connect(self._edited)
        self.web=QWebEngineView(self);self.web.hide()
        self.status=QLabel('等待识别结果；修改下方 LaTeX 后自动更新');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(300);self.timer.timeout.connect(self.render)
        self.web.loadFinished.connect(self._loaded)
        self.web.setUrl(QUrl.fromLocalFile(str(resource_root()/'assets/preview.html')))
    def _loaded(self,ok):
        if self.stopped:return
        self.ready=ok
        if ok:self.render()
        else:self.status.setText('离线预览加载失败，请检查 assets 目录')
    def set_source(self,text):
        self._needs_sync=True;self.editor.invalidate()
        self._source=text
        self._revision+=1;self.timer.start()
    def _edited(self,value):
        if self.stopped or self._needs_sync:return
        value=editor_source(value)
        if value==self._source:return
        self._source=value
        self._revision+=1;self.timer.start()
        self.sourceEdited.emit(value)
    def render(self):
        if not self.ready or self.stopped:return
        self.timer.stop();self._revision+=1;revision=self._revision;source=self._source
        self.status.setText('正在更新预览…')
        self.web.page().runJavaScript('window.ocrRenderStatus=null;renderFormula('+json.dumps(source)+').then(s=>window.ocrRenderStatus={revision:'+str(revision)+',status:s,error:document.getElementById("error").textContent})')
        self._poll(revision,source,0)
    def _poll(self,revision,source,attempt):
        if self.stopped or revision!=self._revision:return
        def received(value):
            if self.stopped or revision!=self._revision:return
            value=json.loads(value) if value else None
            if isinstance(value,dict) and value.get('revision')==revision:
                self.rendered_source=source
                if value.get('error'):
                    self.status.setText('代码需修正，公式区暂保留上次有效内容：'+value['error']);return
                if self._needs_sync:
                    blocks=source_blocks(source)
                    latex=source if len(blocks)<2 else r'\displaylines{'+r'\\'.join(blocks)+'}'
                    self.editor.set_latex(latex);self.editor.set_editable(True);self._needs_sync=False
                self.status.setText('可直接编辑公式，与下方 LaTeX 双向同步' if source.strip() else '等待识别结果；也可在下方输入 LaTeX')
            elif attempt<150:QTimer.singleShot(100,lambda:self._poll(revision,source,attempt+1))
            else:self.status.setText('预览超时，请点击“刷新预览”重试')
        self.web.page().runJavaScript('JSON.stringify(window.ocrRenderStatus)',received)
    def _update_scroll(self):
        if self.stopped or not self.isVisible() or not self.editor.ready:return
        def received(info):
            if self.stopped:return
            bar=self.horizontal_scroll;bar.blockSignals(True)
            try:
                bar.setRange(0,int(info['max']));bar.setPageStep(int(info['width']))
                if not bar.isSliderDown():bar.setValue(int(info['left']))
            finally:bar.blockSignals(False)
        self.editor.scroll_info(received)
    def shutdown(self):
        self.stopped=True;self.timer.stop();self.scroll_timer.stop();self.web.stop();self.editor.stop()
