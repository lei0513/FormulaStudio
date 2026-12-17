import json
import logging
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QUrl, QEvent
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut, QFontDatabase, QFont,QDesktopServices,QIcon
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QTabWidget,QPushButton,QPlainTextEdit,QLabel,QFileDialog,QMessageBox,QComboBox,QLineEdit,QCheckBox,QSystemTrayIcon,QMenu,QStyle,QToolButton,QGroupBox)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PIL import Image
from PIL.ImageQt import ImageQt
from app.capture import Capture
from app.settings import Settings
from app.word_export import export_docx,omml_document
from app.ocr.service import recognize,recognize_many,normalize_image,cuda_ready,clear_notices,pop_notices
from app.ocr.results import formula_blocks
from app.clipboard import mathml_mime,mathml_document
from app.ui.symbol_panel import SymbolPanel
from app.ui.visual_editor import VisualEditor
from app.ui.ocr_preview import OcrFormulaPreview,ComparisonImageLabel
from app.document_state import Document
from app.drafts import Draft
from app.file_io import Conflict, contents, version, save_text
from app.latex_source import displaylines_parts
from app import __version__,hotkey
from app.runtime import resource_root,user_data_dir,install_root,manual_path,resolve_model_dir,model_dir_ready
from app.ui.settings_center import SettingsCenter
from app.converters.core import configure_office_directory
from app.math_fonts import validate_math_font
from app.text_sizes import SIZES

ROOT=resource_root()

class Worker(QThread):
    done=Signal(object)
    failed=Signal(str)
    def __init__(self,fn): super().__init__(); self.fn=fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as exc: self.failed.emit(str(exc))

class MainWindow(QMainWindow):
    capture_shortcut = Signal()

    def __init__(self,data_dir=None,insert_mode=False,insert_result=None):
        super().__init__()
        self.insert_mode=insert_mode
        self.insert_result=insert_result
        # The offscreen Qt platform does not enumerate Windows system fonts.
        if not QFontDatabase.families():
            import os
            for name in ('msyh.ttc','consola.ttf','cambria.ttc'):
                p=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/name
                if p.exists():QFontDatabase.addApplicationFont(str(p))
        self.setFont(QFont('Microsoft YaHei',10))
        self.setWindowIcon(QIcon(str(ROOT/'assets/FormulaStudio.ico')))
        self.setWindowTitle(f'数学公式编辑与转换工具 · Formula Studio V{__version__}'); self.resize(1220,820)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.data_dir=Path(data_dir or user_data_dir()); self.settings=Settings(self.data_dir/'settings.json')
        configured=self.settings.values.get('model_dir','')
        if configured and not Path(configured).is_absolute():
            configured=str((install_root()/configured).resolve());self.settings.values['model_dir']=configured
        try:resolved=resolve_model_dir(configured)
        except RuntimeError:resolved=None
        self._model_notice=''
        if resolved is not None and str(resolved)!=configured:
            self.settings.values['model_dir']=str(resolved)
            self._model_notice='配置的模型目录无效，已自动改用默认模型目录。'
            try:self.settings.save()
            except Exception:pass
        configure_office_directory(self.settings.values['office_xsl_dir'])
        self.font_notice=self.settings.warning
        try:validate_math_font(self.settings.values['font'])
        except ValueError as exc:
            self.font_notice+=' '+str(exc)
            try:
                validate_math_font('Cambria Math');self.settings.values['font']='Cambria Math'
                self.font_notice+=' 当前使用 Cambria Math。'
            except ValueError:self.font_notice+=' 预览可正常使用，请安装数学字体后保存设置。'
        if self._model_notice:
            self.font_notice=(self.font_notice+' ' if self.font_notice else '')+self._model_notice
        self.closed=False
        self.document=Document()
        self.review=Document()
        self.recognition_id=0
        self.worker=None; self.image=None; self.capture=None; self.preview_ready=False
        self.capture_image=False
        self.hotkey_text=self.settings.values['hotkey']; self.hotkey=False; self.hotkey_id=1; self.forced_hotkey=None
        self.capture_message = 0
        self.tabs=QTabWidget(); self.setCentralWidget(self.tabs)
        self.editor_page()
        if not self.insert_mode:
            self.ocr_page(); self.settings_page()
        else:
            self.setWindowTitle('插入公式到 Word · Formula Studio')
            self.resize(980,700)
        self.setStyleSheet('QMainWindow,QWidget{background:#f1f1f1;color:#202020;font-size:13px} QPushButton,QToolButton{background:#fafafa;border:1px solid #bcbcbc;border-radius:2px;padding:5px 8px} QPushButton:hover,QToolButton:hover{background:#e5eff9;border-color:#6094c1} QPlainTextEdit,QLineEdit{background:white;border:1px solid #bbb} QTabBar::tab{padding:7px 18px} QTabBar::tab:selected{background:white;color:#125b94} QGroupBox{margin-top:7px} QMenu{background:white}')
        self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(350); self.timer.timeout.connect(self.render)
        self.editor.textChanged.connect(self.timer.start)
        self.source_timer=QTimer(self);self.source_timer.setSingleShot(True);self.source_timer.setInterval(250)
        self.source_timer.timeout.connect(self.sync_source)
        self.editor.textChanged.connect(self.source_changed)
        self._visual_update=False;self._source_dirty=False;self.document_path=None
        self._editing_source=False
        QApplication.instance().focusChanged.connect(self.editor_focus_changed)
        self.build_editor_menu()
        if not self.insert_mode:
            restore=self.settings.values['restore_drafts']
            self.edit_slot=Draft(self.data_dir/'draft.tex',restore)
            self.ocr_slot=Draft(self.data_dir/'ocr_draft.tex',restore)
            self.previous_slot=Draft(self.data_dir/'previous-draft.tex')
            self.editor.setPlainText(self.edit_slot.text)
            self.ocr_result.setPlainText(self.ocr_slot.text)
        shortcuts=[('Ctrl+Shift+L',self.copy_latex),('Ctrl+Shift+W',self.copy_current_word)]
        if not self.insert_mode:
            shortcuts.append(('Ctrl+O',self.open_image))
        for key,fn in shortcuts:
            shortcut=QShortcut(QKeySequence(key),self); shortcut.activated.connect(lambda f=fn:self.guard(f))
        if not self.insert_mode:
            self.tray=QSystemTrayIcon(self.style().standardIcon(QStyle.SP_ComputerIcon),self)
            menu=QMenu(self); menu.addAction('显示窗口',self.showNormal); menu.addAction('截图识别',self.start_capture); menu.addAction('退出',self.close)
            self.tray.setContextMenu(menu); self.tray.activated.connect(lambda reason:self.showNormal()); self.tray.show()
        self.statusBar().showMessage('本地模式 · 公式识别结果请人工核对')
        if not self.insert_mode:
            failures=[str(slot.path) for slot in (self.edit_slot,self.ocr_slot,self.previous_slot) if slot.error]
            if failures:self.statusBar().showMessage('无法读取或备份，已保护原文件：'+'、'.join(failures))
        QApplication.instance().installEventFilter(self)
        if not self.insert_mode:
            self.capture_message = hotkey.capture_message()
            self.capture_shortcut.connect(self.start_capture, Qt.QueuedConnection)
            self.hotkey_retry = QTimer(self, interval=1500)
            self.hotkey_retry.timeout.connect(self.reclaim_hotkey)
            self.initialise_hotkey()

    def page(self,title):
        w=QWidget(); layout=QVBoxLayout(w); layout.setContentsMargins(18,18,18,18); self.tabs.addTab(w,title); return layout
    def buttons(self,layout,items):
        row=QHBoxLayout(); layout.addLayout(row)
        for title,fn in items:
            b=QPushButton(title); b.clicked.connect(lambda checked=False,f=fn:self.guard(f)); row.addWidget(b)
        row.addStretch()
        return row
    def guard(self,fn):
        try: return fn()
        except Exception as exc:
            logging.exception('用户操作失败：%s',exc)
            self.error(str(exc))
    def error(self,text): QMessageBox.warning(self,'操作未完成',text)
    def initialise_hotkey(self):
        if self.closed:return
        ok,detail=self.apply_hotkey(self.settings.values['hotkey'],self.settings.values['hotkey_force'])
        first_run=not self.settings.values['hotkey_checked']
        if first_run:
            self.settings.values['hotkey_checked']=True
            try:self.settings.save()
            except OSError:pass
        if ok:
            self.settings_center.set_hotkey_status(f'已启用：{self.hotkey_text}'+(f'；{detail}' if detail else '；系统注册成功。'))
            return
        self.settings_center.set_hotkey_status(f'{detail}。可在上方修改组合键，或勾选“强制占用”后保存设置。',error=True)
        self.statusBar().showMessage(detail+'；请在“系统设置”中修改组合键或选择强制占用',20000)
        if first_run and not self.closed:self.show_hotkey_conflict(detail)
    def show_hotkey_conflict(self,detail):
        box=QMessageBox(self)
        box.setWindowTitle('截图快捷键冲突');box.setIcon(QMessageBox.Warning)
        box.setText(f'截图快捷键{detail}。')
        box.setInformativeText('可改用其他组合键，或选择强制占用（拦截其他程序的同名快捷键）。')
        enter=box.addButton('进入设置',QMessageBox.AcceptRole);box.addButton('稍后处理',QMessageBox.RejectRole)
        enter.clicked.connect(lambda:(box.close(),self.open_hotkey_settings()))
        box.buttonClicked.connect(box.close);box.setModal(False);box.show()
        self.tray.showMessage('截图快捷键冲突',f'截图快捷键{detail}。请在系统设置中选择强制占用，或改用其他组合键。',QSystemTrayIcon.Warning,8000)
    def open_hotkey_settings(self):
        self.tabs.setCurrentIndex(2);self.settings_center.hotkey.setFocus()
    def apply_hotkey(self,text,force=False):
        self.release_hotkey()
        self.hotkey_text=text
        hwnd = self.winId()
        hotkey.mark_capture_window(hwnd, 'desktop', text, True)
        ok,detail=hotkey.register(hwnd,self.hotkey_id,text)
        self.hotkey=ok
        if ok:return True,''
        if hotkey.engine_owns_shortcut(text):
            self.hotkey_retry.start()
            return True, 'Word 引擎持有快捷键，由桌面编辑器截图'
        if force:
            try:
                self.forced_hotkey=hotkey.ForcedHotkey(text,self.capture_shortcut.emit)
                self.forced_hotkey.start()
                return True,'已强制占用，并拦截其他程序的同名快捷键'
            except OSError as exc:
                self.forced_hotkey=None
                detail+='；强制占用失败：'+str(exc)
        return False,detail

    def reclaim_hotkey(self):
        if not hotkey.engine_owns_shortcut(self.hotkey_text):
            self.initialise_hotkey()

    def release_hotkey(self):
        self.hotkey_retry.stop()
        hotkey.mark_capture_window(self.winId(), 'desktop', self.hotkey_text, False)
        if self.forced_hotkey is not None:
            try:self.forced_hotkey.stop()
            finally:self.forced_hotkey=None
        if self.hotkey:
            hotkey.unregister(self.winId(),self.hotkey_id)
            self.hotkey=False
    def update_capture_button(self):
        button=getattr(self,'capture_button',None)
        if button is None:return
        button.setText(f'区域截图 {self.hotkey_text}')
        button.setToolTip(f'{self.hotkey_text}：隐藏主窗口后拖选公式区域，松开鼠标自动识别。')
    def source_changed(self):
        self.document.change(self.editor.toPlainText())
        if not self._visual_update:
            self._source_dirty=True;self.visual.invalidate();self.source_timer.start()
    def editor_focus_changed(self,old,new):
        if new is self.editor:self._editing_source=True
        elif new is self.visual or (new is not None and self.visual.isAncestorOf(new)):self._editing_source=False
    def source_active(self):return self.editor.hasFocus() or self._editing_source
    def copy_current_word(self):
        self._copy_request=None
        if not self.visual.ready or self.source_timer.isActive() or self.source_active():return self.copy_word()
        snapshot=self.document.snapshot()
        request=self._copy_request=object()
        render_revision=self.visual.revision
        def copied(value):
            if self.closed or request is not self._copy_request:return
            if self.document.identity!=snapshot[0] or self.visual.revision!=render_revision:return
            # A queued MathLive edit may arrive immediately before its own snapshot.
            if self.document.snapshot()!=snapshot:
                parts=displaylines_parts(value)
                if self.document.text!=('\n\n'.join(parts) if parts is not None else value):return
                self.guard(self.copy_word)
                return
            self.visual_changed(value);self.guard(self.copy_word)
        self.visual.snapshot(copied)
    def insert_structure(self,value):
        if self._source_dirty:
            from app.latex_source import validate_source
            validate_source(self.editor.toPlainText())
            self.source_timer.stop();self.sync_source()
        self.visual.insert(value)
    def sync_source(self):
        from app.latex_source import source_blocks,validate_source
        source=self.editor.toPlainText()
        try:validate_source(source)
        except ValueError as exc:
            self.preview_status.setText('源码尚未完成：'+str(exc));return
        blocks=source_blocks(source)
        value=source if len(blocks)<2 else r'\displaylines{'+r'\\'.join(blocks)+'}'
        self.visual.set_editable(True);self.visual.set_latex(value);self._source_dirty=False
    def visual_changed(self,value):
        if self._source_dirty:return
        self.source_timer.stop()
        # Return the outer multiline wrapper to separate source formulas.
        parts=displaylines_parts(value)
        if parts is not None:value='\n\n'.join(parts)
        if value==self.editor.toPlainText():return
        self._visual_update=True
        try:self.editor.setPlainText(value)
        finally:self._visual_update=False
    def undo_formula(self):
        if self.document.replay(False):
            self.editor.setPlainText(self.document.text)
            return
        if self.visual.ready and not self.source_active():self.visual.command('undo')
        else:self.editor.undo()
    def redo_formula(self):
        if self.document.replay(True):
            self.editor.setPlainText(self.document.text)
            return
        if self.visual.ready and not self.source_active():self.visual.command('redo')
        else:self.editor.redo()
    def clear_formula(self):
        if self.visual.ready and not self.source_active():self.visual.command('selectAll');self.visual.command('deleteBackward')
        else:self.editor.clear()
    def insert_to_word(self):
        if not self.insert_result:
            self.error('未配置 Word 回传通道');return
        if not self.editor.toPlainText().strip():
            self.error('请先输入公式');return
        try:
            Path(self.insert_result).write_text(self.editor.toPlainText(),encoding='utf-8')
        except OSError as exc:
            self.error('插入失败：'+str(exc));return
        self.statusBar().showMessage('已插入到 Word，可继续编辑或关闭窗口')
    def build_editor_menu(self):
        menu=self.menuBar().addMenu('文件(&F)')
        for title,key,fn in [('新建','Ctrl+N',self.new_formula),('打开 LaTeX…','Ctrl+Shift+O',self.open_formula),('保存 LaTeX…','Ctrl+S',self.save_formula)]:
            action=menu.addAction(title);action.setShortcut(key);action.triggered.connect(lambda checked=False,f=fn:self.guard(f))
        menu.addAction('导出 Word 文档…',lambda:self.guard(self.export_editor_word))
        edit=self.menuBar().addMenu('编辑(&E)')
        edit.addAction('撤销',self.undo_formula);edit.addAction('重做',self.redo_formula)
        edit.addAction('复制为 Word 原生公式',lambda:self.guard(self.copy_current_word))
        view=self.menuBar().addMenu('视图(&V)')
        toggle=view.addAction('显示 LaTeX 源码');toggle.setCheckable(True);toggle.setChecked(self.source_group.isChecked())
        toggle.toggled.connect(self.source_group.setChecked);self.source_group.toggled.connect(toggle.setChecked)
        zoom=view.addMenu('编辑区缩放')
        for percent in (100,125,150,200,250,300):
            zoom.addAction(str(percent)+'%',lambda p=percent:self.visual.zoom(round(16*p/100)))
        help_menu=self.menuBar().addMenu('帮助(&H)')
        help_menu.addAction('使用说明书（离线）',lambda:self.guard(self.open_manual))
        help_menu.addAction('作者信息',lambda:QMessageBox.information(self,'作者信息','作者：ZJL\nEMail：zjlchn@qq.com'))
        help_menu.addAction('编辑与粘贴说明',lambda:QMessageBox.information(self,'使用说明','点击公式直接输入；使用方向键移动，Tab 切换空位。\n顶部模板插入分数、根号、矩阵。矩阵内按 Enter 添加行。\n复制 Word 后在 Word 正文按 Ctrl+V，得到原生可编辑公式。\nLaTeX 源码区可导入复杂公式。关闭时自动保存草稿，下次启动恢复。'))
    def new_formula(self):
        self.save_previous_draft();self.document=Document();self.editor.clear();self.document_path=None
    def save_previous_draft(self):
        text=self.editor.toPlainText()
        if not self.insert_mode and text.strip():
            self.previous_slot.commit(text,force=True)

    def save_slot(self,slot,text):
        if not slot.loaded and slot.baseline is not None and text!=slot.text:
            if QMessageBox.question(self,'保留旧稿','覆盖未加载的草稿？'+str(slot.path),
                                    QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:
                return False
        try:
            slot.commit(text,confirmed=True)
        except Conflict as exc:
            if QMessageBox.question(self,'草稿冲突',str(exc)+'。另存本地内容？',
                                    QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:
                return False
            path,_=QFileDialog.getSaveFileName(self,'另存本地草稿','','LaTeX (*.tex)',options=QFileDialog.DontConfirmOverwrite)
            if not path or Path(path).resolve()==slot.path.resolve():return False
            if not self.write_text_file(Path(path),text):return False
            slot.text=text
        return True

    def write_text_file(self,path,text):
        expected=version(contents(path))
        if expected is not None:
            if QMessageBox.question(self,'覆盖文件','确认覆盖 '+str(path)+'？',QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:
                return False
        save_text(path,text,expected)
        return True

    def open_formula(self):
        path,_=QFileDialog.getOpenFileName(self,'打开 LaTeX 公式','','LaTeX (*.tex);;文本 (*.txt)')
        if path:
            value=Path(path).read_text(encoding='utf-8-sig');self.save_previous_draft()
            self.document=Document()
            self.editor.setPlainText(value)
            self.document.saved(self.document.snapshot())
            self.document_path=Path(path)
    def save_formula(self):
        path,_=QFileDialog.getSaveFileName(self,'保存 LaTeX 公式',str(self.document_path or '公式.tex'),'LaTeX (*.tex)',options=QFileDialog.DontConfirmOverwrite)
        if path:
            target=Path(path)
            if not target.suffix:target=target.with_suffix('.tex')
            receipt=self.document.snapshot()
            if not self.write_text_file(target,receipt[2]):return
            if not self.document.saved(receipt):return
            self.document_path=target
            self.statusBar().showMessage('已保存：'+str(target))
    def editor_page(self):
        layout=self.page('公式编辑')
        layout.setContentsMargins(6,6,6,6);layout.setSpacing(5)
        self.symbol_panel=SymbolPanel(self);self.symbol_panel.selected.connect(self.insert_symbol);layout.addWidget(self.symbol_panel)
        self.editor=QPlainTextEdit();self.editor.setFont(QFont('Consolas',11));self.editor.setPlaceholderText('可在此输入或粘贴 LaTeX，自动同步到上方公式区');self.editor.setFixedHeight(120)
        action_items=[('撤销',self.undo_formula),('重做',self.redo_formula),('清空',self.clear_formula),('换行',self.insert_line_break),('增列',self.insert_matrix_column),('复制 LaTeX',self.copy_latex),('复制 MathML（Word）',self.copy_current_word),('导出 DOCX（Word/WPS）',self.export_editor_word),('其他格式导出',self.export_formula)]
        if self.insert_mode:
            action_items.insert(0,('插入到 Word',self.insert_to_word))
        actions=self.buttons(layout,action_items)
        self.size_button=QToolButton();self.size_button.setText('Tₜ 字号');self.size_button.setPopupMode(QToolButton.InstantPopup);self.size_button.setToolTip('为选中公式设置字号；未选中时插入空的字号命令，不添加字符')
        menu=QMenu(self.size_button)
        for label,command,points in SIZES:
            action=menu.addAction('abc123ABC ['+label+']');action.setFont(QFont('Cambria Math',points));action.setData(command);action.setToolTip('\\'+command)
            action.triggered.connect(lambda checked=False,c=command:self.guard(lambda:self.apply_text_size(c)))
        self.size_button.setMenu(menu);actions.insertWidget(5,self.size_button)
        for button in self.tabs.widget(0).findChildren(QPushButton):
            if button.text()=='复制 MathML（Word）':button.setToolTip('复制当前编辑公式的 MathML，切换到 Microsoft Word 按 Ctrl+V 粘贴。')
            elif button.text()=='增列':button.setToolTip('先点击矩阵单元格，再在当前列右侧增加一列；可撤销')
        self.visual=VisualEditor();layout.addWidget(self.visual,1)
        self.visual.latexChanged.connect(self.visual_changed)
        self.visual.initialized.connect(lambda:self.visual.zoom(round(16*self.settings.values['editor_zoom']/100)))
        self.visual.initialized.connect(lambda:self.preview_status.setText('就绪 · 直接点击公式编辑，使用顶部模板插入结构'))
        self.source_group=QCheckBox('LaTeX 源码（可直接修改）');self.source_group.setChecked(self.settings.values['show_source'])
        self.source_group.toggled.connect(self.editor.setVisible);self.source_group.toggled.connect(lambda shown:setattr(self,'_editing_source',False) if not shown else None)
        layout.addWidget(self.source_group);layout.addWidget(self.editor)
        self.editor.setVisible(self.source_group.isChecked())
        self.web=QWebEngineView(self);self.web.hide()
        self.symbol_panel.set_renderer(self.web)
        self.web.loadFinished.connect(self.preview_loaded)
        self.web.setUrl(QUrl.fromLocalFile(str(ROOT/'assets/preview.html')))
        self.preview_status=QLabel('正在加载本地公式编辑器…'); layout.addWidget(self.preview_status)
    def insert_symbol(self,latex,placeholder=''):
        if '#?' in latex or '#@' in latex:
            self.guard(lambda:self.insert_structure(latex));return
        if self.visual.ready and not self.source_active():
            self.insert_structure(latex);return
        from PySide6.QtGui import QTextCursor
        cursor=self.editor.textCursor();start=cursor.selectionStart();selected=cursor.selectedText().replace('\u2029','\n')
        token='{'+placeholder+'}' if placeholder else ''
        offset=latex.find(token) if token else -1
        if selected and offset>=0:
            latex=latex[:offset]+'{'+selected+'}'+latex[offset+len(token):]
        cursor.beginEditBlock();cursor.insertText(latex);cursor.endEditBlock()
        if not selected and offset>=0:
            cursor.setPosition(start+offset+1);cursor.setPosition(start+offset+1+len(placeholder),QTextCursor.KeepAnchor)
        self.editor.setTextCursor(cursor);self.editor.setFocus()
    def insert_line_break(self):
        if self.visual.ready and not self.source_active():
            self.visual.command('addRowAfter');return
        cursor=self.editor.textCursor()
        cursor.beginEditBlock();cursor.insertText('\n\n');cursor.endEditBlock()
        self.editor.setTextCursor(cursor);self.editor.setFocus()
    def insert_matrix_column(self):
        if not self.visual.ready or self.source_active() or self._source_dirty:
            self.statusBar().showMessage('请先点击公式区中的矩阵单元格，再点击“增列”');return
        self.visual.command('addColumnAfter')
    def apply_text_size(self,command):
        if self.visual.ready and not self.source_active():
            names=[row[1] for row in SIZES]
            if command not in names:raise ValueError('未知的公式字号')
            self.visual.apply_size(names.index(command)+1);return
        from PySide6.QtGui import QTextCursor
        if command not in {row[1] for row in SIZES}:raise ValueError('未知的公式字号')
        cursor=self.editor.textCursor();start=cursor.selectionStart();selected=cursor.selectedText().replace('\u2029','\n')
        if selected:
            try:blocks=formula_blocks(selected)
            except ValueError:blocks=[selected]
        else:blocks=[]
        text='\n\n'.join('{\\'+command+' '+block+'}' for block in blocks) if selected else '\\'+command+'{ }'
        cursor.beginEditBlock();cursor.insertText(text);cursor.endEditBlock()
        if not selected:
            cursor.setPosition(start+len(command)+2)
        self.editor.setTextCursor(cursor);self.editor.setFocus()
    def preview_loaded(self,ok):
        self.preview_ready=ok
        if ok:self.render()
        else:self.preview_status.setText('离线预览加载失败，请检查 assets 目录中的文件')
    def render(self):
        if not self.preview_ready or self.closed:return
        value=json.dumps(self.editor.toPlainText(),ensure_ascii=True)
        request=getattr(self,'preview_request',0)+1;self.preview_request=request
        self.preview_status.setText('正在更新预览…')
        self.web.page().runJavaScript('window.uiPreviewRequest='+str(request)+';window.uiPreviewStatus=null;renderFormula('+value+').then(status=>{if(window.uiPreviewRequest==='+str(request)+')window.uiPreviewStatus=status;});')
        self.poll_preview(request,0)
    def poll_preview(self,request,attempt):
        if self.closed or request!=self.preview_request:return
        def received(value):
            if self.closed or request!=self.preview_request:return
            status=json.loads(value) if value else None
            if status is not None:self.preview_status.setText(status)
            elif attempt<150:QTimer.singleShot(100,lambda:self.poll_preview(request,attempt+1))
            else:self.preview_status.setText('预览处理超时，请缩短公式后重试')
        self.web.page().runJavaScript('JSON.stringify(window.uiPreviewStatus)',received)
    def copy_latex(self): QApplication.clipboard().setText(self.editor.toPlainText())
    def copy_word(self):
        validate_math_font(self.settings.values['font'])
        formulas=formula_blocks(self.editor.toPlainText())
        QApplication.clipboard().setMimeData(mathml_mime(formulas,self.settings.values['font']))
        self.statusBar().showMessage(f'已复制 {len(formulas)} 个公式的 MathML，可在 Word 中按 Ctrl+V 粘贴')
    def export_editor_word(self):
        self.save_word_formulas(formula_blocks(self.editor.toPlainText()),'编辑公式.docx')
    def export_formula(self):
        p,kind=QFileDialog.getSaveFileName(self,'导出公式','','Word (*.docx);;LaTeX (*.tex);;MathML (*.mml);;OMML (*.xml);;SVG (*.svg);;PNG (*.png)')
        if not p:return
        path=Path(p);latex=self.editor.toPlainText()
        if not path.suffix:
            import re
            match=re.search(r'\*(\.\w+)',kind)
            path=path.with_suffix(match[1] if match else '.docx')
            if path.exists() and QMessageBox.question(self,'确认覆盖',f'文件已存在，是否覆盖？\n{path}')!=QMessageBox.Yes:return
        suffix=path.suffix.lower()
        if suffix not in ('.docx','.tex','.mml','.xml','.svg','.png'):raise ValueError('请选择支持的导出格式')
        if suffix in ('.docx','.mml','.xml'):validate_math_font(self.settings.values['font'])
        if suffix=='.docx': export_docx(formula_blocks(latex),path,self.settings.values['font'])
        elif suffix in ('.svg','.png'):
            self.export_image(path,latex)
        else:
            data=mathml_document(formula_blocks(latex),self.settings.values['font']) if suffix=='.mml' else omml_document(formula_blocks(latex),self.settings.values['font']) if suffix=='.xml' else latex
            if suffix=='.tex':self.write_text_file(path,data)
            else:path.write_text(data,encoding='utf-8')
    def write_svg(self,path,value):
        if not value:self.error('预览未成功渲染');return
        path.write_text(value,encoding='utf-8')
    def write_png(self,path,value):
        import base64
        if not value:self.error('预览未成功渲染');return
        path.write_bytes(base64.b64decode(value.split(',',1)[1]))
    def export_image(self,path,latex):
        import uuid
        self.timer.stop()
        key=uuid.uuid4().hex
        self.web.page().runJavaScript('exportCurrent('+json.dumps(latex)+','+json.dumps(path.suffix.lower())+','+json.dumps(key)+');')
        self.poll_export(path,key,0)
    def poll_export(self,path,key,attempt):
        if self.closed:return
        def result(value):
            if self.closed:return
            state=json.loads(value) if value else None
            if state:
                def save():
                    if state.get('error'):raise ValueError(state['error'])
                    if path.suffix.lower()=='.png':self.write_png(path,state['value'])
                    else:self.write_svg(path,state['value'])
                try:self.guard(save)
                finally:self.web.page().runJavaScript('delete window.exports['+json.dumps(key)+']')
            elif attempt<150:QTimer.singleShot(100,lambda:self.poll_export(path,key,attempt+1))
            else:self.error('图片导出超时，请确认预览成功后重试')
        self.web.page().runJavaScript('JSON.stringify(window.exports?.['+json.dumps(key)+'])',result)
    def ocr_page(self):
        layout=self.page('截图与高级识别')
        self.buttons(layout,[('打开图片',self.open_image),('剪贴板图片',self.paste_image),(f'区域截图 {self.hotkey_text}',self.start_capture),('识别',self.run_ocr),('清空',self.clear_ocr)])
        row=QHBoxLayout(); layout.addLayout(row)
        self.device=QComboBox(); self.device.addItems(['cpu','cuda']); self.device.setCurrentText(self.settings.values['device']); row.addWidget(self.device)
        self.device_hint=QLabel(); self.device_hint.setWordWrap(True); row.addWidget(self.device_hint)
        self.device.currentTextChanged.connect(self.refresh_device_hint)
        self.refresh_device_hint()
        self.multi=QCheckBox('自动识别多行公式'); self.multi.setChecked(self.settings.values['auto_multiline']); row.addWidget(self.multi); row.addStretch()
        layout.addWidget(QLabel('默认逐行识别，结果按从上到下排列，空行分隔；分段函数或方程组需要整体识别时可取消勾选。'))
        comparison=QHBoxLayout();layout.addLayout(comparison,2)
        image_panel=QWidget();image_layout=QVBoxLayout(image_panel);image_layout.setContentsMargins(0,0,0,0)
        image_layout.addWidget(QLabel('原始图片'))
        self.image_view=ComparisonImageLabel('导入图片、粘贴图片或截图后识别');image_layout.addWidget(self.image_view,1)
        comparison.addWidget(image_panel,1);self.ocr_preview=OcrFormulaPreview(self);comparison.addWidget(self.ocr_preview,1)
        self.ocr_preview.editor.initialized.connect(lambda:self.ocr_preview.editor.zoom(round(16*self.settings.values['editor_zoom']/100)))
        layout.addWidget(QLabel('LaTeX 识别结果（与右侧公式双向同步）'))
        self.ocr_result=QPlainTextEdit(); self.ocr_result.setPlaceholderText('识别结果可在这里校正'); layout.addWidget(self.ocr_result,1)
        self.ocr_result.textChanged.connect(lambda:self.review.change(self.ocr_result.toPlainText()))
        self.ocr_result.textChanged.connect(lambda:self.ocr_preview.set_source(self.ocr_result.toPlainText()))
        self.ocr_preview.sourceEdited.connect(self.ocr_visual_changed)
        self.ocr_info=QLabel('多行公式可分别校正，再复制 MathML 或导出 DOCX。'); layout.addWidget(self.ocr_info)
        self.buttons(layout,[('送入编辑器',self.use_ocr),('复制 LaTeX',self.copy_ocr_latex),('复制 MathML（Word）',self.copy_ocr_mathml),('导出 DOCX（Word/WPS）',self.export_ocr_word),('导出识别结果',self.export_ocr)])
        self.capture_button=None
        for button in self.tabs.widget(1).findChildren(QPushButton):
            if button.text()=='复制 MathML（Word）':button.setToolTip('复制 MathML 代码到剪贴板，可直接粘贴到 Microsoft Word 中。')
            elif button.text().startswith('区域截图'):self.capture_button=button
        self.update_capture_button()
    def clear_ocr(self):
        if self.worker is not None and self.worker.isRunning():
            self.statusBar().showMessage('识别正在进行，请等待完成后再清空');return
        self.ocr_result.clear();self.ocr_preview.set_source('')
        self.ocr_info.setText('识别结果已清空，原图保留，可重新识别或输入公式。')
    def ocr_visual_changed(self,value):
        self.review.change(value)
        self.ocr_result.blockSignals(True)
        try:self.ocr_result.setPlainText(value)
        finally:self.ocr_result.blockSignals(False)
    def set_image(self,image):
        if self.worker is not None and self.worker.isRunning():
            self.error('已有任务正在处理，请等待完成后再更换图片');return False
        self.image = normalize_image(image)
        self.review=Document()
        preview = self.image
        if preview.width > 950 or preview.height > 240:
            scale = min(950 / preview.width, 240 / preview.height)
            size = (max(1, round(preview.width * scale)), max(1, round(preview.height * scale)))
            preview = preview.resize(size, Image.Resampling.LANCZOS, reducing_gap=2)
        self.image_view.setPixmap(QPixmap.fromImage(ImageQt(preview)))
        self.tabs.setCurrentIndex(1)
        self.ocr_result.clear();self.ocr_info.setText('图片已更新，请识别后校正结果。')
        return True
    def open_image(self):
        p,_=QFileDialog.getOpenFileName(self,'打开图片','','图片 (*.png *.jpg *.jpeg *.bmp *.webp)')
        if p:
            with Image.open(p) as im:self.set_image(im)
    def paste_image(self):
        if self.worker is not None and self.worker.isRunning():
            self.error('已有任务正在处理，请等待完成后再粘贴图片');return
        q=QApplication.clipboard().image()
        if q.isNull(): raise ValueError('剪贴板中没有图片')
        if q.width() * q.height() > 40_000_000:
            raise ValueError('图片超过 4000 万像素，请裁剪后再试')
        q = q.convertToFormat(QImage.Format_RGBA8888)
        image = Image.frombytes('RGBA', (q.width(), q.height()), q.constBits(),
                                'raw', 'RGBA', q.bytesPerLine())
        if self.set_image(image):
            self.run_ocr()
    def eventFilter(self,watched,event):
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and self.tabs.currentIndex()==0:
            if isinstance(watched,QWidget) and (watched is self.editor or self.editor.isAncestorOf(watched)
                    or watched is self.visual or self.visual.isAncestorOf(watched)):
                undo=event.matches(QKeySequence.Undo)
                redo=event.matches(QKeySequence.Redo)
                if (undo and self.document.at_boundary(False)) or (redo and self.document.at_boundary(True)):
                    if event.type()==QEvent.KeyPress:
                        if undo:self.undo_formula()
                        else:self.redo_formula()
                    event.accept()
                    return True
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and self.tabs.currentIndex()==1:
            if isinstance(watched,QWidget) and (watched is self or self.isAncestorOf(watched)) and event.matches(QKeySequence.Paste):
                mime=QApplication.clipboard().mimeData()
                if mime is not None and mime.hasImage():
                    if event.type()==QEvent.KeyPress:self.guard(self.paste_image)
                    event.accept();return True
        return super().eventFilter(watched,event)
    def start_capture(self):
        if self.closed:return
        if self.worker is not None and self.worker.isRunning():self.error('已有任务正在处理，请等待完成后再截图');return
        if getattr(self,'capture_pending',False) or self.capture is not None:return
        self.capture_pending=True; self.capture_image=False
        # Hide the window first so the overlay never grabs the application itself.
        self.hide(); QTimer.singleShot(250,self.show_capture)
    def show_capture(self):
        if self.closed:return
        self.capture=Capture(); self.capture.captured.connect(self.capture_result); self.capture.destroyed.connect(self.capture_closed)
        self.capture.setAttribute(Qt.WA_DeleteOnClose); self.capture.show()
    def capture_result(self,image):
        self.capture_image=self.set_image(image)
    def capture_closed(self):
        self.capture=None;self.capture_pending=False
        if self.closed:return
        captured=self.capture_image;self.capture_image=False
        self.showNormal();self.raise_();self.activateWindow()
        if captured:
            self.ocr_info.setText('截图完成，正在自动识别…')
            QTimer.singleShot(0,lambda:self.guard(self.run_ocr))
    def background(self,fn,done):
        if self.worker is not None and self.worker.isRunning(): self.error('已有任务正在处理，请稍候');return
        self.worker=Worker(fn);self.worker.done.connect(done);self.worker.failed.connect(self.error);self.worker.finished.connect(lambda:self.statusBar().showMessage('任务结束'));self.worker.start();self.statusBar().showMessage('正在处理，请稍候…')
    def refresh_device_hint(self):
        ready,detail=cuda_ready()
        if ready:
            self.device_hint.setText('CUDA 可用：'+detail)
            self.device.setToolTip('cuda：'+detail)
        else:
            self.device_hint.setText('CUDA 不可用：'+detail+'；选择 cuda 时识别自动使用 CPU')
            self.device.setToolTip('cuda：'+detail+'；识别时自动回退 CPU')
    def run_ocr(self):
        if self.image is None: raise ValueError('请先导入图片')
        image=self.image.copy();device=self.device.currentText();multi=self.multi.isChecked()
        def work():
            clear_notices()
            folder=str(resolve_model_dir(self.settings.values['model_dir']))
            if multi: return '\n\n'.join(r['latex'] for r in recognize_many(image,device,folder))
            return recognize(image,device,folder)
        if self.worker is not None and self.worker.isRunning():
            self.error('已有任务正在处理，请稍候');return
        token=self.begin_recognition()
        self.background(work,lambda result:self.finish_recognition(token,result))

    def begin_recognition(self):
        self.recognition_id+=1
        return self.recognition_id,self.review.snapshot()

    def finish_recognition(self,token,text):
        task,start=token
        current=self.review.snapshot()
        if self.closed or task!=self.recognition_id or current[0]!=start[0]:return
        if current!=start and text!=self.review.text:
            response=QMessageBox.question(self,'保留人工校正','识别期间内容已修改。采用以下结果？\n'+text,
                                          QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)
            if response!=QMessageBox.Yes or self.closed or task!=self.recognition_id or current!=self.review.snapshot():return
        self.show_ocr_result(text)

    def show_ocr_result(self,text):
        self.ocr_result.setPlainText(text)
        try:
            count=len(formula_blocks(text)) if text.strip() else 0
            self.ocr_info.setText(f'识别完成：{count} 条公式，按从上到下排列（可直接修改结果）。')
        except ValueError:
            self.ocr_info.setText('识别完成，部分公式结构不完整，请校正结果后再复制或导出。')
        notices=pop_notices()
        if notices:
            message='；'.join(notices)
            self.ocr_info.setText(self.ocr_info.text()+' · '+message)
            self.statusBar().showMessage(message,15000)
    def use_ocr(self):
        text=self.ocr_text('送入编辑器')
        if not text or not text.strip():
            self.statusBar().showMessage('没有可送入的识别结果',5000)
            return
        before=self.document.snapshot()
        review=self.review.snapshot()
        if before[2]==text:
            self.tabs.setCurrentIndex(0)
            return
        if before[2].strip():
            answer=QMessageBox.question(self,'替换公式','用识别结果替换当前公式？可撤销。',
                                        QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)
            if answer!=QMessageBox.Yes or self.closed:return
            if before!=self.document.snapshot() or review!=self.review.snapshot():return
        self.document.replace(text)
        self.editor.setPlainText(text)
        self.tabs.setCurrentIndex(0)
    def export_ocr(self):
        text=self.ocr_text('导出')
        if text is None:return
        p,_=QFileDialog.getSaveFileName(self,'保存识别结果','','LaTeX (*.tex)',options=QFileDialog.DontConfirmOverwrite)
        if p:self.write_text_file(Path(p),text)
    def ocr_text(self,action):
        return self.ocr_result.toPlainText()
    def ocr_formulas(self,action):
        text=self.ocr_text(action)
        return None if text is None else formula_blocks(text)
    def copy_ocr_mathml(self):
        validate_math_font(self.settings.values['font'])
        formulas=self.ocr_formulas('复制')
        if formulas is None:return
        mime=mathml_mime(formulas,self.settings.values['font'])
        QApplication.clipboard().setMimeData(mime)
        self.statusBar().showMessage(f'已复制 {len(formulas)} 个公式的 MathML，可在 Word 中粘贴；若版本不支持，请导出 DOCX。')
    def copy_ocr_latex(self):
        formulas=self.ocr_formulas('复制')
        if formulas is None:return
        QApplication.clipboard().setText('\n\n'.join(formulas))
        self.statusBar().showMessage(f'已复制 {len(formulas)} 条 LaTeX 公式')
    def export_ocr_word(self):
        formulas=self.ocr_formulas('导出')
        if formulas is None:return
        self.save_word_formulas(formulas,'识别公式.docx')
    def save_word_formulas(self,formulas,default_name):
        validate_math_font(self.settings.values['font'])
        p,_=QFileDialog.getSaveFileName(self,'导出可编辑 Word 公式',default_name,'Word/WPS 文档 (*.docx)')
        if not p:return
        path=Path(p)
        if path.suffix.lower()!='.docx':
            path=path.with_name(path.name+'.docx')
            if path.exists() and QMessageBox.question(self,'确认覆盖',f'文件已存在，是否覆盖？\n{path}')!=QMessageBox.Yes:return
        export_docx(formulas,path,self.settings.values['font'])
        self.statusBar().showMessage(f'已导出 {len(formulas)} 个可编辑 Word 公式：{path}')
    def settings_page(self):
        layout=self.page('系统设置');self.settings_center=SettingsCenter(self.settings.values,self);layout.addWidget(self.settings_center)
        self.font=self.settings_center.font;self.model_dir=self.settings_center.model_dir;self.font_status=self.settings_center.status
        if self.font_notice:self.font_status.setText(self.font_notice)
        self.settings_center.saveRequested.connect(lambda:self.guard(self.save_settings))
        self.settings_center.diagnosticsRequested.connect(lambda:self.guard(self.show_diagnostics))
        self.settings_center.dataRequested.connect(lambda:self.guard(self.open_data_directory))
        self.settings_center.helpRequested.connect(lambda:self.guard(self.open_manual))
        self.settings_center.registerWordRequested.connect(lambda:self.guard(self.register_word_addin))
        for quick,central in [(self.device,self.settings_center.device)]:
            quick.currentTextChanged.connect(central.setCurrentText);central.currentTextChanged.connect(quick.setCurrentText)
        self.multi.toggled.connect(self.settings_center.auto_multiline.setChecked);self.settings_center.auto_multiline.toggled.connect(self.multi.setChecked)
    def register_word_addin(self):
        import winreg
        vsto=self._locate_addin_vsto()
        if vsto is None:
            raise ValueError('未找到 Word 加载项（FormulaStudio.WordAddin.vsto 与 .dll）。请先构建加载项或使用完整安装包。')
        manifest='file:///'+str(vsto.resolve()).replace('\\','/')+'|vstolocal'
        key_path=r'Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,key_path) as key:
            winreg.SetValueEx(key,'FriendlyName',0,winreg.REG_SZ,'Formula Studio 公式工具')
            winreg.SetValueEx(key,'Description',0,winreg.REG_SZ,'LaTeX 与 Word 原生公式互转')
            winreg.SetValueEx(key,'LoadBehavior',0,winreg.REG_DWORD,3)
            winreg.SetValueEx(key,'Manifest',0,winreg.REG_SZ,manifest)
        self.statusBar().showMessage('已在 Word 中注册加载项，请重启 Word 生效。')
        QMessageBox.information(self,'注册成功','已注册 Word 加载项。\n\n请完全退出并重新打开 Word，即可看到“公式”选项卡。\n\n清单：'+manifest)
    def _locate_addin_vsto(self):
        root=install_root();candidates=[root/'Addin']
        cur=root
        for _ in range(4):
            candidates.append(cur/'addin'/'FormulaStudio.WordAddin'/'bin'/'Release')
            cur=cur.parent
        for folder in candidates:
            vsto=folder/'FormulaStudio.WordAddin.vsto'
            if vsto.is_file() and (folder/'FormulaStudio.WordAddin.dll').is_file():
                return vsto
        return None
    def save_settings(self):
        previous=self.settings.values.copy()
        from app.settings import validate_fields,commit_settings
        values=validate_fields(self.settings_center.values());family=values['font']
        if family!=previous['font']:validate_math_font(family)
        if not values['model_dir']:raise ValueError('模型目录不能为空')
        model_path=Path(values['model_dir']).expanduser()
        if not model_path.is_absolute():model_path=install_root()/model_path
        values['model_dir']=str(model_path.resolve())
        office=values['office_xsl_dir']
        try:hotkey_detail=commit_settings(self.settings,values,self.apply_hotkey,self.hotkey_text)
        except OSError as exc:
            self.settings_center.set_hotkey_status(str(exc),True)
            self.update_capture_button()
            raise
        self.update_capture_button()
        configure_office_directory(office);self.source_group.setChecked(values['show_source'])
        pixels=round(16*values['editor_zoom']/100);self.visual.zoom(pixels);self.ocr_preview.editor.zoom(pixels)
        self.settings_center.set_hotkey_status(f'已启用：{self.hotkey_text}'+(f'；{hotkey_detail}。' if hotkey_detail else '；系统注册成功。'))
        self.font_status.setText('复制及导出字体：'+family+'；预览和符号面板使用固定字体。');self.statusBar().showMessage('设置已保存，复制及导出字体已更新')
    def show_diagnostics(self):
        from app.diagnostics import compatibility_report
        report=compatibility_report(self.model_dir.text());report['data_dir']=str(self.data_dir)
        self.settings_center.diagnostic.setPlainText(json.dumps(report,ensure_ascii=False,indent=2))
    def open_data_directory(self):
        self.data_dir.mkdir(parents=True,exist_ok=True);QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.data_dir)))
    def open_manual(self):
        path=manual_path()
        if not path.is_file():raise ValueError('未找到离线说明书，请检查安装是否完整')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def nativeEvent(self,eventType,message):
        if self.hotkey or self.capture_message:
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            registered = self.hotkey and msg.message == hotkey.WM_HOTKEY and msg.wParam == self.hotkey_id
            forwarded = self.capture_message and msg.message == self.capture_message
            if registered or (forwarded and (msg.wParam, msg.lParam) == hotkey.parse(self.hotkey_text)):
                self.capture_shortcut.emit()
                return True,0
        return super().nativeEvent(eventType,message)
    def _confirm_close_insert(self):
        if not self.editor.toPlainText().strip():
            return True
        if not self.settings.values.get('insert_close_confirm',True):
            return True
        box=QMessageBox(self);box.setWindowTitle('插入公式');box.setIcon(QMessageBox.Question)
        box.setText('关闭后会把当前公式插入到 Word 光标处。\n确定关闭吗？')
        check=QCheckBox('下次不再提示');box.setCheckBox(check)
        ok=box.addButton('插入并关闭',QMessageBox.AcceptRole);box.addButton('取消',QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is ok:
            if check.isChecked():
                self.settings.values['insert_close_confirm']=False
                try:self.settings.save()
                except OSError:pass
            return True
        return False
    def closeEvent(self,event):
        if self.worker is not None and self.worker.isRunning():
            self.error('识别任务正在运行，请等待完成后退出');event.ignore();return
        if self.insert_mode:
            if not self._confirm_close_insert():
                event.ignore();return
            if self.insert_result:
                try:
                    Path(self.insert_result).write_text(self.editor.toPlainText(),encoding='utf-8')
                except OSError as exc:
                    self.error('公式写回失败：'+str(exc));event.ignore();return
            self.closed=True;self.timer.stop();self.source_timer.stop()
            self.visual.stop();self.web.stop()
            QApplication.instance().removeEventFilter(self)
            QApplication.instance().focusChanged.disconnect(self.editor_focus_changed)
            event.accept();return
        try:
            if not self.save_slot(self.edit_slot,self.editor.toPlainText()) or not self.save_slot(self.ocr_slot,self.ocr_result.toPlainText()):
                event.ignore();return
        except OSError as exc:
            self.error('草稿保存失败，窗口将保留，请另存公式后重试：'+str(exc));event.ignore();return
        self.tray.hide()
        self.closed=True;self.timer.stop();self.source_timer.stop()
        self.visual.stop();self.web.stop();self.ocr_preview.shutdown()
        QApplication.instance().removeEventFilter(self)
        QApplication.instance().focusChanged.disconnect(self.editor_focus_changed)
        self.release_hotkey()
        event.accept()
