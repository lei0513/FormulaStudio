import json
import logging
import shutil
import tempfile
from pathlib import Path
from app.hotkey import DEFAULT as DEFAULT_HOTKEY,normalize as normalize_hotkey
from app.runtime import default_model_dir

class Settings:
    def __init__(self,path):
        self.path=Path(path)
        self.values=dict(font='Cambria Math',device='cpu',model_dir=str(default_model_dir()),auto_multiline=True,show_source=True,restore_drafts=True,editor_zoom=200,office_xsl_dir='',hotkey=DEFAULT_HOTKEY,hotkey_force=False,hotkey_checked=False)
        self.warning=''
        if self.path.exists():
            try:
                saved=json.loads(self.path.read_text(encoding='utf-8-sig'))
                if not isinstance(saved,dict):raise ValueError('设置内容必须是 JSON 对象')
                invalid=[]
                for key,value in saved.items():
                    if key not in self.values:continue
                    valid=isinstance(value,str) and bool(value.strip())
                    if key in ('auto_multiline','show_source','restore_drafts','hotkey_force','hotkey_checked'):valid=type(value) is bool
                    elif key=='editor_zoom':valid=type(value) is int and 75<=value<=400
                    elif key=='office_xsl_dir':valid=isinstance(value,str)
                    elif key=='device':valid=value in ('cpu','cuda')
                    elif key=='hotkey':
                        try:value=normalize_hotkey(value)
                        except ValueError:valid=False
                    if valid:self.values[key]=value.strip() if isinstance(value,str) else value
                    else:invalid.append(key)
                if invalid:raise ValueError('无效设置项：'+', '.join(invalid))
            except (OSError,ValueError,UnicodeError) as exc:
                self.warning='部分设置无法读取，已使用默认值；保存时会备份原文件。'+str(exc)
                logging.warning(self.warning)
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.warning and self.path.exists():
            backup=self.path.with_suffix('.invalid.json')
            if backup.exists():
                from uuid import uuid4
                backup=backup.with_name(backup.stem+'-'+uuid4().hex+backup.suffix)
            shutil.copy2(self.path,backup)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,suffix='.tmp',delete=False) as stream:
            temp=Path(stream.name)
            try:stream.write(json.dumps(self.values,ensure_ascii=False,indent=2))
            except Exception:
                stream.close();temp.unlink(missing_ok=True);raise
        try:temp.replace(self.path)
        finally:temp.unlink(missing_ok=True)
        self.warning=''
