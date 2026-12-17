"""Offline structured math input hosted in Qt WebEngine."""
import json
from pathlib import Path
from PySide6.QtCore import QObject,Signal,Slot,QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from app.runtime import resource_root

class EditorBridge(QObject):
    latexChanged=Signal(str,int)
    initialized=Signal()
    @Slot(str,int)
    def changed(self,value,revision):self.latexChanged.emit(value,revision)
    @Slot()
    def loaded(self):self.initialized.emit()

class VisualEditor(QWebEngineView):
    latexChanged=Signal(str)
    initialized=Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.ready=False;self._pending='';self._queue=[];self._revision=0
        self.bridge=EditorBridge(self)
        self.channel=QWebChannel(self.page());self.channel.registerObject('editorBridge',self.bridge)
        self.page().setWebChannel(self.channel)
        self.bridge.latexChanged.connect(self._changed)
        self.bridge.initialized.connect(self._loaded)
        self.setUrl(QUrl.fromLocalFile(str(resource_root()/'assets/editor.html')))
    def _loaded(self):
        self.ready=True;self.set_latex(self._pending)
        queue,self._queue=self._queue,[]
        for script,callback in queue:self._run(script,callback)
        self.initialized.emit()
    def _run(self,script,callback=None):
        if not self.ready:self._queue.append((script,callback));return
        if callback is None:self.page().runJavaScript(script)
        else:self.page().runJavaScript(script,callback)
    def set_latex(self,value):
        self._pending=value
        self._revision+=1
        if self.ready:self._run('editorApi.set('+json.dumps(value)+','+str(self._revision)+')')
    def _changed(self,value,revision):
        if revision==self._revision:self.latexChanged.emit(value)
    def set_editable(self,value):self._run('mf.inert='+json.dumps(not bool(value)))
    @property
    def revision(self):return self._revision
    def invalidate(self):
        self._revision+=1;self.set_editable(False)
    def insert(self,value):self._run('editorApi.insert('+json.dumps(value)+')')
    def command(self,value):self._run('editorApi.command('+json.dumps(value)+')')
    def snapshot(self,callback):self._run('editorApi.snapshot()',callback)
    def scroll_info(self,callback):
        self._run('JSON.stringify(editorApi.scrollInfo())',lambda value:callback(json.loads(value)) if value else None)
    def scroll_to(self,value):self._run('editorApi.scrollToX('+str(int(value))+')')
    def apply_size(self,value):self._run('editorApi.style('+json.dumps(value)+')')
    def zoom(self,pixels):self._run('editorApi.zoom('+str(int(pixels))+')')
