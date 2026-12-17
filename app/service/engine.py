"""Headless engine started by the Word add-in.

It owns the named pipe service and the screenshot hotkey, so the add-in only
has to send requests and insert the returned MathML.
"""
import ctypes
import logging
import sys
import threading
import time

from PySide6.QtCore import QMetaObject,QThread,Qt,QTimer,Signal,Slot
from PySide6.QtWidgets import QApplication,QWidget

from app import __version__,hotkey
from app.capture import Capture
from app.clipboard import mathml_mime
from app.drafts import Draft
from app.ocr import service as ocr
from app.runtime import resolve_model_dir,user_data_dir
from app.service import protocol
from app.service.dispatch import Service,ServiceError
from app.service.pipe import PipeServer

IDLE_SECONDS=30
UNLOAD_SECONDS=10*60
EXIT_SECONDS=30*60
SYNCHRONIZE=0x00100000

class Recognizer(QThread):
    done=Signal(object)
    failed=Signal(str)
    def __init__(self,image,device,model_dir,multi):
        super().__init__()
        self.image=image;self.device=device;self.model_dir=model_dir;self.multi=multi
    def run(self):
        try:
            if self.multi:
                blocks=[{'latex':item['latex'],'box':list(item['box'])} for item in ocr.recognize_many(self.image,self.device,self.model_dir)]
            else:
                blocks=[{'latex':ocr.recognize(self.image,self.device,self.model_dir),'box':None}]
            self.done.emit(blocks)
        except Exception as exc:self.failed.emit(str(exc))

class Warmer(QThread):
    done=Signal(str)
    failed=Signal(str)
    def __init__(self,device,model_dir):
        super().__init__();self.device=device;self.model_dir=model_dir
    def run(self):
        try:self.done.emit(ocr.prepare(self.device,self.model_dir))
        except Exception as exc:self.failed.emit(str(exc))

class EngineWindow(QWidget):
    """Hidden widget: gives the hotkey a window handle and hosts the pipe server."""
    capture_requested = Signal(object, str)

    def __init__(self,pipe_name,parent_pid=None):
        super().__init__(None,Qt.Tool)
        self.setWindowTitle('Formula Studio 引擎')
        self.resize(1,1)
        self.parent_pid=parent_pid
        self.capture=None;self.capture_pending=False;self.captured=False;self.captured_image=None
        self.capture_connection = None
        self.capture_document = ''
        self.capture_requested.connect(self.start_capture, Qt.QueuedConnection)
        self.worker=None;self.warmer=None;self.closing=False
        self.hotkey_active=False;self.hotkey_id=1;self.forced_hotkey=None
        self.service=Service(user_data_dir(),hotkey_status=self._hotkey_status,apply_hotkey=self._apply_hotkey,trigger_capture=self._trigger_capture)
        self.service.emit=self._broadcast
        self.hotkey_text=self.service.settings.values['hotkey']
        self.last_activity=time.monotonic()
        self.parent_gone=threading.Event()
        self.server=PipeServer(pipe_name,self._handle)
        self.server.start()
        self.winId()  # create the native window used by RegisterHotKey
        ok,detail=self._apply_hotkey(self.hotkey_text,self.service.settings.values['hotkey_force'])
        logging.info('引擎热键：%s %s',self.hotkey_text,detail)
        self.idle=QTimer(self);self.idle.setInterval(IDLE_SECONDS*1000);self.idle.timeout.connect(self._idle_tick);self.idle.start()
        self.watch=QTimer(self);self.watch.setInterval(500);self.watch.timeout.connect(self._watch_tick);self.watch.start()
        self._start_watchdog()
        QTimer.singleShot(0,self._warmup)

    def _hotkey_status(self):
        return {'registered':self.hotkey_active,'text':self.hotkey_text,'forced':self.forced_hotkey is not None}

    def _apply_hotkey(self,text,force=False):
        self.release_hotkey()
        self.hotkey_text=text
        ok,detail=hotkey.register(int(self.winId()),self.hotkey_id,text)
        if ok:
            self.hotkey_active=True
            hotkey.mark_capture_window(self.winId(), 'engine', text, True)
            return True,''
        if force:
            try:
                self.forced_hotkey=hotkey.ForcedHotkey(text,lambda:QTimer.singleShot(0,self._hotkey_capture))
                self.forced_hotkey.start()
                self.hotkey_active=True
                hotkey.mark_capture_window(self.winId(), 'engine', text, True)
                return True,'已强制占用，并拦截其他程序的同名快捷键'
            except OSError as exc:
                self.forced_hotkey=None
                detail+='；强制占用失败：'+str(exc)
        self.hotkey_active=False
        return False,detail

    def release_hotkey(self):
        if self.forced_hotkey is not None:
            try:self.forced_hotkey.stop()
            finally:self.forced_hotkey=None
        if self.hotkey_active:
            hotkey.mark_capture_window(self.winId(), 'engine', self.hotkey_text, False)
            hotkey.unregister(int(self.winId()),self.hotkey_id)
            self.hotkey_active=False

    def nativeEvent(self,eventType,message):
        if self.hotkey_active:
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            if msg.message==hotkey.WM_HOTKEY and msg.wParam==self.hotkey_id:
                QTimer.singleShot(0,self._hotkey_capture)
                return True,0
        return super().nativeEvent(eventType,message)

    def _hotkey_capture(self):
        if not self.closing and not hotkey.forward_capture_to_desktop(self.hotkey_text):
            self.start_capture()

    def _warmup(self):
        settings=self.service.settings.values
        try:model_dir=str(resolve_model_dir(settings['model_dir']))
        except RuntimeError as exc:
            logging.warning('模型未就绪：%s',exc)
            return
        logging.info('开始预热识别模型：%s（%s）',model_dir,settings['device'])
        self.warmer=Warmer(settings['device'],model_dir)
        self.warmer.done.connect(lambda device:logging.info('模型预热完成：%s',device))
        self.warmer.failed.connect(lambda detail:logging.warning('模型预热失败：%s',detail))
        self.warmer.start()

    def _handle(self,connection,message):
        self._touch()
        message_id=message.get('id')
        if not isinstance(message_id,str) or not message_id:
            connection.send(protocol.failure(None,protocol.BAD_REQUEST,'请求缺少 id'))
            return
        method=message.get('method')
        if not isinstance(method,str) or not method:
            connection.send(protocol.failure(message_id,protocol.BAD_REQUEST,'请求缺少 method'))
            return
        try:result=self.service.handle(method,message.get('params'),connection)
        except ServiceError as exc:
            connection.send(protocol.failure(message_id,exc.code,exc.message,exc.detail))
        except Exception as exc:
            logging.exception('引擎处理 %s 失败',method)
            connection.send(protocol.failure(message_id,protocol.INTERNAL,'引擎内部错误',str(exc)))
        else:
            connection.send(protocol.response(message_id,result))
        if self.service.shutdown_requested:
            QMetaObject.invokeMethod(self,'shutdown',Qt.QueuedConnection)

    def _touch(self):
        self.last_activity=time.monotonic()

    def _idle_tick(self):
        if self.worker is not None and self.worker.isRunning():return
        idle=time.monotonic()-self.last_activity
        if idle>UNLOAD_SECONDS:
            ocr.unload()
        if idle>EXIT_SECONDS and self.server.client_count()==0:
            logging.info('空闲退出')
            self.shutdown()

    def _watch_tick(self):
        if self.parent_gone.is_set():
            logging.info('Word 进程已结束，引擎退出')
            self.shutdown()

    def _start_watchdog(self):
        if not self.parent_pid:return
        def watch():
            kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
            handle=kernel32.OpenProcess(SYNCHRONIZE,False,int(self.parent_pid))
            if not handle:
                self.parent_gone.set();return
            try:kernel32.WaitForSingleObject(handle,0xFFFFFFFF)
            finally:kernel32.CloseHandle(handle)
            self.parent_gone.set()
        threading.Thread(target=watch,name='parent-watch',daemon=True).start()

    def _trigger_capture(self, connection, document):
        self.capture_requested.emit(connection, document)

    @Slot(object, str)
    def start_capture(self, connection=None, document=''):
        if self.closing or self.capture_pending or (self.worker is not None and self.worker.isRunning()):
            self._send_capture_event(connection, 'ocr.capture_ended', {'message': '已有截图任务，请稍后重试。'})
            return
        self.capture_slot=Draft(user_data_dir()/'ocr_draft.tex')
        self.capture_connection = connection
        self.capture_document = document
        self.capture_pending=True;self.captured=False;self.captured_image=None
        QTimer.singleShot(250,self._show_capture)

    def _show_capture(self):
        self.capture=Capture()
        self.capture.captured.connect(self._captured)
        self.capture.destroyed.connect(self._capture_closed)
        self.capture.setAttribute(Qt.WA_DeleteOnClose)
        self.capture.show()

    def _captured(self,image):
        self.captured_image=image
        self.captured=True

    def _capture_closed(self):
        self.capture = None
        if not self.captured:
            self._capture_ended('截图已取消。')
            return
        image=self.captured_image;self.captured=False;self.captured_image=None
        settings=self.service.settings.values
        try:model_dir=str(resolve_model_dir(settings['model_dir']))
        except RuntimeError as exc:
            self._capture_failed(str(exc))
            return
        self.worker=Recognizer(image,settings['device'],model_dir,settings['auto_multiline'])
        self.worker.done.connect(self._recognized)
        self.worker.failed.connect(self._capture_failed)
        self.worker.start()

    def _reset_capture(self):
        self.capture_pending = False
        self.capture_connection = None
        self.capture_document = ''

    def _capture_ended(self, message):
        connection = self.capture_connection
        self._reset_capture()
        self._send_capture_event(connection, 'ocr.capture_ended', {'message': message})

    @Slot(str)
    def _capture_failed(self, detail):
        logging.warning('截图识别失败：%s', detail)
        self._capture_ended('截图识别失败：' + detail)

    @staticmethod
    def _send_capture_event(connection, event, data):
        if connection is None or connection.closed:
            return False
        try:
            connection.send(protocol.notification(event, data))
            return True
        except (OSError, protocol.ProtocolError):
            logging.exception('截图通知发送失败：%s', event)
            return False

    def _payload(self,latex_list):
        font=self.service.settings.values['font']
        blocks=[]
        for latex in latex_list:
            try:block=self.service.payload_for_formulas([latex],font)['blocks'][0]
            except ServiceError:block={'latex':latex,'mathml':'','rtf_base64':''}
            blocks.append(block)
        return {'blocks':blocks,'font':font,'source':'hotkey'}

    @Slot(object)
    def _recognized(self,blocks):
        slot=vars(self).get('capture_slot') or Draft(user_data_dir()/'ocr_draft.tex',False)
        self.capture_slot=None
        connection, document = self.capture_connection, self.capture_document
        self._reset_capture()
        self._touch()
        latex_list=[item['latex'] for item in blocks]
        warning=''
        try:slot.commit('\n\n'.join(latex_list),force=True)
        except OSError as exc:
            warning='未更新识别草稿：'+str(exc)
            logging.warning(warning)
        if connection is not None:
            payload = self._payload(latex_list)
            payload['document'] = document
            if warning:payload['warning']=warning
            if self._send_capture_event(connection, 'ocr.result', payload):
                return
        try:QApplication.clipboard().setMimeData(mathml_mime(latex_list,self.service.settings.values['font']))
        except Exception:logging.exception('识别结果复制到剪贴板失败')

    def _broadcast(self,message):
        self.server.broadcast(message)

    @Slot()
    def shutdown(self):
        if self.closing:return
        self.closing=True
        self.release_hotkey()
        for thread in (self.worker,self.warmer):
            if thread is not None and thread.isRunning():thread.wait(60000)
        self.server.stop()
        self.close()
        QApplication.instance().quit()

def _single_instance(name='Local\\FormulaStudio-Engine-v1'):
    kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel32.CreateMutexW.restype=ctypes.c_void_p
    handle=kernel32.CreateMutexW(None,False,name)
    return handle,ctypes.get_last_error()==183

def run_engine(pipe_name,parent_pid=None):
    """Start the engine; returns the process exit code."""
    mutex,already=_single_instance()
    if already:
        logging.info('已有引擎实例在运行，当前进程退出')
        return 4
    app=QApplication.instance() or QApplication([sys.argv[0]])
    window=EngineWindow(pipe_name,parent_pid)
    logging.info('引擎就绪：%s',pipe_name)
    try:return app.exec()
    finally:
        if window is not None:window.closing=True
