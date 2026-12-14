"""Recoverable UTF-8 drafts written by atomic replacement."""
import logging,os,shutil,tempfile
from pathlib import Path
from uuid import uuid4

def load_draft(path):
    path=Path(path)
    if not path.exists():return ''
    try:return path.read_text(encoding='utf-8-sig')
    except UnicodeError:
        backup=path.with_name(path.stem+'.invalid-'+uuid4().hex+path.suffix)
        try:shutil.copy2(path,backup)
        except OSError:
            logging.exception('无法备份损坏草稿，原文件保留：%s',path);return ''
        logging.warning('损坏草稿已保留：%s',backup);return ''
    except OSError:
        logging.exception('无法读取草稿：%s',path);return ''

def save_draft(path,text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False,suffix='.tmp') as stream:
        temporary=Path(stream.name)
        try:stream.write(text);stream.flush();os.fsync(stream.fileno())
        except Exception:
            stream.close();temporary.unlink(missing_ok=True);raise
    try:temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)
