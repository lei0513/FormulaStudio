"""Named pipe transport for the engine, its Word client and verification tools.

Handles are opened for overlapped I/O: the engine may broadcast a screenshot
result while a read is pending, and a blocking synchronous handle would
deadlock the two directions against each other.

Only Windows implements this; elsewhere the protocol stays importable and the
pipe classes raise a readable error.
"""
import logging
import queue
import threading
import time
import uuid

from .protocol import ProtocolError,encode,read_frame,request

try:
    import pywintypes
    import win32api
    import win32event
    import win32file
    import win32pipe
    import win32security
    WINDOWS=True
except ImportError:  # pragma: no cover - CI without pywin32
    WINDOWS=False

PIPE_PREFIX=r'\\.\pipe\FormulaStudio-'
PIPE_SUFFIX='-v1'
BUFFER_BYTES=65536
ERROR_FILE_NOT_FOUND=2
ERROR_INVALID_HANDLE=6
ERROR_PIPE_BUSY=231
ERROR_BROKEN_PIPE=109
ERROR_NO_DATA=232
ERROR_PIPE_NOT_CONNECTED=233
ERROR_PIPE_STATE_INVALID=230
ERROR_OPERATION_ABORTED=995
ERROR_IO_INCOMPLETE=996
ERROR_IO_PENDING=997
ERROR_PIPE_CONNECTED=535

class RemoteError(Exception):
    """An error response returned by the engine."""
    def __init__(self,code,message,detail=''):
        super().__init__(message or code)
        self.code=code
        self.message=message
        self.detail=detail

def _require_windows():
    if not WINDOWS:
        raise RuntimeError('命名管道仅支持 Windows 且需要 pywin32')

def current_sid():
    _require_windows()
    token=win32security.OpenProcessToken(win32api.GetCurrentProcess(),win32security.TOKEN_QUERY)
    try:
        user=win32security.GetTokenInformation(token,win32security.TokenUser)[0]
        return win32security.ConvertSidToStringSid(user)
    finally:
        token.Close()

def default_pipe_name():
    return PIPE_PREFIX+current_sid()+PIPE_SUFFIX

def _security_attributes():
    """Owner and SYSTEM only: the add-in and engine run as the same user."""
    descriptor=win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        'D:P(A;;GA;;;SY)(A;;GA;;;OW)',win32security.SDDL_REVISION_1)
    attributes=win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR=descriptor
    return attributes

def _overlapped():
    overlapped=pywintypes.OVERLAPPED()
    overlapped.hEvent=win32event.CreateEvent(None,True,False,None)
    return overlapped

class Connection:
    """One pipe instance. Reads frames and writes length-prefixed JSON."""
    def __init__(self,handle):
        self.handle=handle
        self.closed=False
        self._send_lock=threading.Lock()

    def _read_exact(self,size):
        data=b''
        while len(data)<size:
            try:chunk=self._read_some(size-len(data))
            except pywintypes.error as exc:
                if exc.winerror in (ERROR_BROKEN_PIPE,ERROR_NO_DATA,ERROR_PIPE_NOT_CONNECTED,ERROR_OPERATION_ABORTED,ERROR_INVALID_HANDLE):
                    raise EOFError from exc
                raise
            if not chunk:raise EOFError
            data+=chunk
        return data

    def _read_some(self,size):
        buffer=win32file.AllocateReadBuffer(size)
        overlapped=_overlapped()
        try:
            error,_=win32file.ReadFile(self.handle,buffer,overlapped)
        except pywintypes.error as exc:
            if exc.winerror!=ERROR_IO_PENDING:raise
            error=ERROR_IO_PENDING
        if error==ERROR_IO_PENDING:
            win32event.WaitForSingleObject(overlapped.hEvent,win32event.INFINITE)
        try:transferred=win32file.GetOverlappedResult(self.handle,overlapped,False)
        except pywintypes.error as exc:
            if exc.winerror in (ERROR_BROKEN_PIPE,ERROR_NO_DATA,ERROR_PIPE_NOT_CONNECTED,ERROR_OPERATION_ABORTED,ERROR_INVALID_HANDLE):
                raise EOFError from exc
            raise
        return bytes(buffer[:transferred])

    def read(self):
        """Return the next message or None when the peer closed the connection."""
        try:
            return read_frame(self._read_exact)
        except EOFError:
            return None

    def send(self,message):
        payload=encode(message)
        overlapped=_overlapped()
        with self._send_lock:
            try:
                error,_=win32file.WriteFile(self.handle,payload,overlapped)
                if error==ERROR_IO_PENDING:
                    win32event.WaitForSingleObject(overlapped.hEvent,win32event.INFINITE)
                    win32file.GetOverlappedResult(self.handle,overlapped,False)
            except pywintypes.error as exc:
                raise ConnectionError('管道写入失败：'+str(exc)) from exc

    def close(self):
        if self.closed:return
        self.closed=True
        try:win32file.CloseHandle(self.handle)
        except pywintypes.error:pass

class PipeServer:
    """Accept loop plus one worker thread per client; handler(connection,message)."""
    def __init__(self,name,handler,max_connections=4):
        _require_windows()
        self.name=name
        self.handler=handler
        self.max_connections=max_connections
        self._stop=threading.Event()
        self._lock=threading.Lock()
        self._connections=[]
        self._listen=None
        self._ready=threading.Event()
        self._thread=None
        self._security=_security_attributes()

    def start(self):
        self._thread=threading.Thread(target=self._accept_loop,name='pipe-accept',daemon=True)
        self._thread.start()
        self._ready.wait(5)
        return self

    def client_count(self):
        with self._lock:return len(self._connections)

    def broadcast(self,message):
        with self._lock:connections=list(self._connections)
        for connection in connections:
            try:connection.send(message)
            except (ConnectionError,OSError):self._drop(connection)

    def _drop(self,connection):
        connection.close()
        with self._lock:
            if connection in self._connections:self._connections.remove(connection)

    def _connect(self,handle):
        """Wait for a client on an overlapped instance; False when listening stopped.

        Windows may complete ConnectNamedPipe without signalling the event when a
        client connected between CreateNamedPipe and this call, so completion is
        also polled instead of trusting the event alone.
        """
        overlapped=_overlapped()
        try:
            win32pipe.ConnectNamedPipe(handle,overlapped)
            logging.debug('ConnectNamedPipe 已排队')
        except pywintypes.error as exc:
            if exc.winerror==ERROR_PIPE_CONNECTED:
                logging.debug('ConnectNamedPipe 客户端已连接')
                return not self._stop.is_set()
            if exc.winerror!=ERROR_IO_PENDING:raise
            logging.debug('ConnectNamedPipe 等待中（997）')
        while not self._stop.is_set():
            signaled=win32event.WaitForSingleObject(overlapped.hEvent,50)==win32event.WAIT_OBJECT_0
            if signaled:
                try:
                    win32file.GetOverlappedResult(handle,overlapped,False)
                    logging.debug('连接完成')
                    return True
                except pywintypes.error as exc:
                    if exc.winerror==ERROR_PIPE_CONNECTED:return True
                    if exc.winerror in (ERROR_OPERATION_ABORTED,ERROR_BROKEN_PIPE,ERROR_NO_DATA,ERROR_PIPE_NOT_CONNECTED,ERROR_INVALID_HANDLE):
                        logging.debug('连接中止 %s',exc.winerror)
                        return False
                    if exc.winerror!=ERROR_IO_INCOMPLETE:raise
            # A client may connect before the overlapped connect reports completion;
            # PeekNamedPipe succeeds only on an established instance.
            try:
                win32pipe.PeekNamedPipe(handle,0)
                logging.debug('连接已建立（peek）')
                return True
            except pywintypes.error as exc:
                if exc.winerror in (ERROR_PIPE_NOT_CONNECTED,ERROR_PIPE_STATE_INVALID):continue
                if exc.winerror in (ERROR_OPERATION_ABORTED,ERROR_BROKEN_PIPE,ERROR_INVALID_HANDLE):
                    return False
                raise
        return False

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                handle=win32pipe.CreateNamedPipe(
                    self.name,win32pipe.PIPE_ACCESS_DUPLEX|win32file.FILE_FLAG_OVERLAPPED,
                    win32pipe.PIPE_TYPE_BYTE|win32pipe.PIPE_READMODE_BYTE|win32pipe.PIPE_WAIT,
                    win32pipe.PIPE_UNLIMITED_INSTANCES,BUFFER_BYTES,BUFFER_BYTES,0,self._security)
            except pywintypes.error:
                if self._stop.is_set():return
                logging.exception('创建命名管道实例失败')
                time.sleep(0.2)
                continue
            with self._lock:
                if self._stop.is_set():
                    win32file.CloseHandle(handle)
                    return
                self._listen=handle
            self._ready.set()
            logging.debug('管道实例已创建，等待客户端')
            try:
                connected=self._connect(handle)
            except pywintypes.error:
                with self._lock:self._listen=None
                try:win32file.CloseHandle(handle)
                except pywintypes.error:pass
                if self._stop.is_set():return
                logging.exception('等待管道客户端失败')
                time.sleep(0.1)
                continue
            with self._lock:self._listen=None
            if not connected or self._stop.is_set():
                try:win32file.CloseHandle(handle)
                except pywintypes.error:pass
                return
            connection=Connection(handle)
            with self._lock:
                too_many=len(self._connections)>=self.max_connections
                if not too_many:self._connections.append(connection)
            if too_many:
                logging.warning('管道连接数已达上限 %s，拒绝新客户端',self.max_connections)
                connection.close()
                continue
            threading.Thread(target=self._serve,args=(connection,),name='pipe-client',daemon=True).start()

    def _serve(self,connection):
        try:
            while not self._stop.is_set():
                try:message=connection.read()
                except ProtocolError as exc:
                    logging.warning('管道消息格式错误：%s',exc)
                    break
                except (OSError,pywintypes.error):
                    break
                if message is None:break
                logging.debug('收到管道请求 %s',message.get('method'))
                try:self.handler(connection,message)
                except Exception:
                    logging.exception('处理管道请求失败')
        finally:
            self._drop(connection)

    def stop(self):
        self._stop.set()
        with self._lock:
            listen=self._listen
            self._listen=None
            connections=list(self._connections)
            self._connections=[]
        if listen is not None:
            try:win32file.CloseHandle(listen)
            except pywintypes.error:pass
        for connection in connections:connection.close()
        if self._thread is not None:self._thread.join(2)

class PipeClient:
    """Blocking request helper with a background reader for notifications."""
    def __init__(self,name,connect_timeout=10):
        _require_windows()
        self.name=name
        self._connect(connect_timeout)
        self._responses={}
        self._lock=threading.Lock()
        self.notifications=queue.Queue()
        self._closed=threading.Event()
        self._reader=threading.Thread(target=self._read_loop,name='pipe-reader',daemon=True)
        self._reader.start()

    def _connect(self,timeout):
        deadline=time.monotonic()+timeout
        while True:
            try:
                handle=win32file.CreateFile(
                    self.name,win32file.GENERIC_READ|win32file.GENERIC_WRITE,0,None,
                    win32file.OPEN_EXISTING,win32file.FILE_FLAG_OVERLAPPED,None)
                break
            except pywintypes.error as exc:
                if exc.winerror in (ERROR_FILE_NOT_FOUND,ERROR_PIPE_BUSY) and time.monotonic()<deadline:
                    time.sleep(0.05)
                    continue
                raise ConnectionError('无法连接引擎管道 '+self.name+'：'+str(exc)) from exc
        logging.debug('客户端已连接 %s',self.name)
        self._connection=Connection(handle)

    @property
    def connected(self):
        return not self._closed.is_set()

    def _read_loop(self):
        while not self._closed.is_set():
            try:message=self._connection.read()
            except (ProtocolError,OSError,pywintypes.error):
                break
            if message is None:break
            if 'id' in message and ('ok' in message or 'error' in message):
                with self._lock:slot=self._responses.pop(message['id'],None)
                if slot is not None:
                    slot[0]=message
                    slot[1].set()
                    continue
            self.notifications.put(message)
        self._closed.set()

    def request(self,method,params=None,timeout=30):
        if self._closed.is_set():raise ConnectionError('引擎连接已关闭')
        message_id=uuid.uuid4().hex
        slot=[None,threading.Event()]
        with self._lock:self._responses[message_id]=slot
        self._connection.send(request(message_id,method,params))
        if not slot[1].wait(timeout):
            with self._lock:self._responses.pop(message_id,None)
            raise TimeoutError('等待 '+method+' 响应超时（'+str(timeout)+' 秒）')
        message=slot[0]
        if not message.get('ok'):
            error=message.get('error') or {}
            raise RemoteError(error.get('code','INTERNAL'),error.get('message',''),error.get('detail',''))
        return message.get('result')

    def close(self):
        self._closed.set()
        self._connection.close()
