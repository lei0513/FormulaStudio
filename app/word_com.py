"""Connect verification tools to a genuine Microsoft Word instance.

WPS Office and similar suites can claim the Word.Application ProgID, and Word
cannot create its work files when the temporary folder is unusable.  Office
Math verification must not silently run against such a server, so the helper
starts WINWORD.EXE directly inside a private temporary folder, accepts only an
instance that reports itself as Microsoft Word, and never leaves a hidden
automation process behind.
"""
import os
import subprocess
import time
from pathlib import Path
import win32com.client

def is_microsoft_word(application):
    try:
        name=str(application.Name).strip().lower()
        location=str(application.Path).strip().lower()
        return name=='microsoft word' and 'wps' not in location and 'kingsoft' not in location
    except Exception:
        return False

def word_executable():
    import winreg
    candidates=[]
    for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        for subkey in (r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE',
                       r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE'):
            try:
                with winreg.OpenKey(hive,subkey) as key:candidates.append(winreg.QueryValue(key,None))
            except OSError:pass
    for variable in ('ProgramFiles','ProgramFiles(x86)'):
        base=Path(os.environ.get(variable,'C:/Program Files'))/'Microsoft Office'
        for folder in ('root/Office16','Office16','Office15','Office14'):
            candidates.append(str(base/folder/'WINWORD.EXE'))
    for value in candidates:
        if value and Path(value).is_file():return Path(value)
    raise RuntimeError('未找到 Microsoft Word 安装，请安装 Word 2013 或更高版本')

def running_word_pids():
    try:
        result=subprocess.run(['tasklist','/FI','IMAGENAME eq WINWORD.EXE','/FO','CSV','/NH'],capture_output=True,text=True,timeout=15)
        return [line for line in result.stdout.splitlines() if line.lower().startswith('"winword.exe"')]
    except (OSError,subprocess.SubprocessError):
        return []

def progid_server():
    """Executable that currently answers the Word.Application ProgID."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'Word.Application\CLSID') as key:
            clsid=str(winreg.QueryValue(key,None)).strip()
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+clsid+'\\LocalServer32') as key:
            command=str(winreg.QueryValue(key,None)).strip()
        return command.split('"')[1] if command.startswith('"') else command.split(' ')[0]
    except (OSError,IndexError):
        return ''

def word_temp_dir():
    """Private temporary folder Word can always write its work files into."""
    from app.runtime import user_data_dir
    folder=user_data_dir()/'word-temp';folder.mkdir(parents=True,exist_ok=True)
    probe=folder/'write-probe.tmp';probe.write_bytes(b'probe');probe.unlink()
    return folder

def dispatch_word(timeout=60):
    """Return an isolated, hidden Word instance owned by this check."""
    if running_word_pids():
        raise RuntimeError('检测到已打开的 Word。为保护现有文档，请先关闭 Word 再执行 Word 验证。')
    word_temp=str(word_temp_dir())
    environment=os.environ.copy();environment['TEMP']=word_temp;environment['TMP']=word_temp
    process=subprocess.Popen([str(word_executable()),'/automation'],env=environment)
    try:
        return wait_for_word(process,word_temp,timeout)
    except Exception:
        process.kill()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:pass
        raise

def wait_for_word(process,word_temp,timeout):
    deadline=time.monotonic()+timeout;foreign=''
    while time.monotonic()<deadline:
        time.sleep(0.5)
        if process.poll() is not None:
            raise RuntimeError(f'Microsoft Word 启动后立即退出（代码 {process.returncode}）；临时目录：{word_temp}')
        try:
            application=win32com.client.GetActiveObject('Word.Application')
        except Exception:
            continue
        if is_microsoft_word(application):
            application.Visible=False
            application.DisplayAlerts=0
            return application
        try:foreign=str(application.Path)
        except Exception:foreign=foreign or '未知程序'
    server=progid_server()
    hijack=server if server and 'winword.exe' not in server.lower() else ''
    if foreign or hijack:
        raise RuntimeError('Word.Application 已被其他程序占用：'+(foreign or hijack)+'。请退出 WPS 等程序后重试。')
    raise RuntimeError('无法连接 Microsoft Word；Word.Application 可能被 WPS 等程序占用。')
