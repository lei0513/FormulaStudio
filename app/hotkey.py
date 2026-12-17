"""Global screenshot hotkey: parsing, registration and the force-occupy fallback."""
import ctypes
import sys

DEFAULT='Ctrl+Alt+Z'
MOD_ALT=0x0001
MOD_CONTROL=0x0002
MOD_SHIFT=0x0004
MOD_WIN=0x0008
MOD_NOREPEAT=0x4000
ERROR_HOTKEY_ALREADY_REGISTERED=1409
WM_HOTKEY = 0x0312
_CAPTURE_MESSAGE = 'FormulaStudio.DesktopCapture.v1'
_MODIFIERS=(('ctrl','Ctrl',MOD_CONTROL),('control','Ctrl',MOD_CONTROL),('alt','Alt',MOD_ALT),('shift','Shift',MOD_SHIFT),('win','Win',MOD_WIN),('meta','Win',MOD_WIN))
_ORDER=(('Ctrl',MOD_CONTROL),('Alt',MOD_ALT),('Shift',MOD_SHIFT),('Win',MOD_WIN))

def _virtual_key(token):
    name=token.strip()
    if len(name)==1 and name.isascii() and name.isalnum():return ord(name.upper())
    upper=name.upper()
    if upper.startswith('F') and upper[1:].isdigit() and 1<=int(upper[1:])<=24:return 0x70+int(upper[1:])-1
    raise ValueError('不支持的按键：'+name)

def parse(text):
    """Return (modifiers, virtual key) or raise ValueError with a readable reason."""
    if not isinstance(text,str) or not text.strip():raise ValueError('快捷键不能为空')
    tokens=[token.strip() for token in text.split('+')]
    if any(not token for token in tokens):raise ValueError('快捷键格式不正确：'+str(text))
    modifiers=0;key=None
    for token in tokens:
        for alias,label,value in _MODIFIERS:
            if token.lower()==alias:
                modifiers|=value;break
        else:
            if key is not None:raise ValueError('快捷键只能包含一个按键：'+str(text))
            key=_virtual_key(token)
    if key is None:raise ValueError('快捷键需要包含字母、数字或 F1–F24 按键')
    if not modifiers:raise ValueError('全局快捷键需要 Ctrl、Alt、Shift、Win 中的至少一个')
    return modifiers,key

def _key_label(key):
    return 'F'+str(key-0x6F) if 0x70<=key<=0x87 else chr(key)

def label(text):
    modifiers,key=parse(text)
    return '+'.join([name for name,value in _ORDER if modifiers&value]+[_key_label(key)])

def normalize(text):
    """Canonical form used in settings, menus and dialogs."""
    return label(text)

def register(hwnd,hotkey_id,text):
    """Register the global hotkey; the reason explains conflicts instead of failing silently."""
    if sys.platform!='win32':return False,'仅 Windows 支持全局截图快捷键'
    from ctypes import wintypes
    modifiers,key=parse(text)
    try:user32=ctypes.WinDLL('user32',use_last_error=True)
    except OSError:return False,'无法加载 Windows 用户接口'
    user32.RegisterHotKey.restype=wintypes.BOOL
    user32.RegisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT]
    if user32.RegisterHotKey(hwnd,int(hotkey_id),modifiers|MOD_NOREPEAT,key):return True,''
    code=ctypes.get_last_error()
    if code==ERROR_HOTKEY_ALREADY_REGISTERED:return False,f'{label(text)} 已被其他程序占用'
    return False,f'{label(text)} 注册失败（Windows 错误 {code}）'

def unregister(hwnd,hotkey_id):
    if sys.platform!='win32':return
    from ctypes import wintypes
    try:user32=ctypes.WinDLL('user32')
    except OSError:return
    user32.UnregisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int]
    user32.UnregisterHotKey(hwnd,int(hotkey_id))

def _window_property(role, text):
    modifiers, key = parse(text)
    return f'{_CAPTURE_MESSAGE}.{role}.{modifiers}.{key}'

def mark_capture_window(hwnd, role, text, enabled):
    """Advertise the window's capture shortcut for the other Formula Studio process."""
    if sys.platform != 'win32':
        return
    from ctypes import wintypes
    user32 = ctypes.WinDLL('user32')
    name = _window_property(role, text)
    if enabled:
        user32.SetPropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE]
        user32.SetPropW(hwnd, name, 1)
    else:
        user32.RemovePropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        user32.RemovePropW.restype = wintypes.HANDLE
        user32.RemovePropW(hwnd, name)

def _capture_windows(role, text):
    if sys.platform != 'win32':
        return []
    from ctypes import wintypes
    import win32gui
    user32 = ctypes.WinDLL('user32')
    user32.GetPropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    user32.GetPropW.restype = wintypes.HANDLE
    name = _window_property(role, text)
    windows = []

    def collect(hwnd, _):
        if user32.GetPropW(hwnd, name):
            windows.append(hwnd)
        return True

    win32gui.EnumWindows(collect, None)
    return windows

def capture_message():
    if sys.platform != 'win32':
        return 0
    import win32gui
    return win32gui.RegisterWindowMessage(_CAPTURE_MESSAGE)

def engine_owns_shortcut(text):
    return bool(_capture_windows('engine', text))

def forward_capture_to_desktop(text):
    windows = _capture_windows('desktop', text)
    if not windows:
        return False
    import pywintypes
    import win32gui
    foreground = win32gui.GetForegroundWindow()
    windows.sort(key=lambda hwnd: (hwnd == foreground, win32gui.IsWindowVisible(hwnd)), reverse=True)
    message = capture_message()
    modifiers, key = parse(text)
    for hwnd in windows:
        try:
            win32gui.PostMessage(hwnd, message, modifiers, key)
            return True
        except pywintypes.error:
            continue
    return False

class ForcedHotkey:
    """Swallow the combo with a low-level keyboard hook when RegisterHotKey is taken.

    Windows refuses RegisterHotKey once another process owns the combination, so
    "强制占用" keeps the combination available here by consuming the key before
    the owning application sees it.
    """
    WH_KEYBOARD_LL=13
    _MODIFIER_KEYS=((MOD_CONTROL,0x11),(MOD_ALT,0x12),(MOD_SHIFT,0x10),(MOD_WIN,0x5B))
    def __init__(self,text,on_pressed):
        self.modifiers,self.key=parse(text)
        self.on_pressed=on_pressed
        self.handle=None
        self._callback=None
    def start(self):
        if sys.platform!='win32':raise OSError('仅 Windows 支持强制占用快捷键')
        from ctypes import wintypes
        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_=[('vkCode',wintypes.DWORD),('scanCode',wintypes.DWORD),('flags',wintypes.DWORD),('time',wintypes.DWORD),('dwExtraInfo',ctypes.c_void_p)]
        prototype=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM)
        user32=ctypes.WinDLL('user32',use_last_error=True);kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel32.GetModuleHandleW.restype=wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes=[wintypes.LPCWSTR]
        user32.SetWindowsHookExW.restype=wintypes.HHOOK
        user32.SetWindowsHookExW.argtypes=[ctypes.c_int,prototype,wintypes.HINSTANCE,wintypes.DWORD]
        user32.CallNextHookEx.restype=ctypes.c_ssize_t
        user32.CallNextHookEx.argtypes=[wintypes.HHOOK,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM]
        def callback(code,message,data):
            if code==0:
                event=ctypes.cast(data,ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if event.vkCode==self.key and message in (0x0100,0x0104) and self._modifiers_down():
                    try:self.on_pressed()
                    except Exception:pass
                    return 1
            return user32.CallNextHookEx(None,code,message,data)
        self._callback=prototype(callback)
        handle=user32.SetWindowsHookExW(self.WH_KEYBOARD_LL,self._callback,kernel32.GetModuleHandleW(None),0)
        if not handle:
            self._callback=None
            raise OSError('无法安装全局键盘钩子')
        self.handle=handle
    def _modifiers_down(self):
        user32=ctypes.WinDLL('user32')
        return all(user32.GetAsyncKeyState(key)&0x8000 for flag,key in self._MODIFIER_KEYS if self.modifiers&flag)
    def stop(self):
        if self.handle and sys.platform=='win32':
            from ctypes import wintypes
            try:
                user32=ctypes.WinDLL('user32')
                user32.UnhookWindowsHookEx.argtypes=[wintypes.HHOOK]
                user32.UnhookWindowsHookEx(self.handle)
            except OSError:pass
        self.handle=None;self._callback=None
