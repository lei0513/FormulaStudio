"""Build a source release without environments, user data, logs or weights."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
# Fixed archive timestamp keeps the release byte-identical between rebuilds.
STAMP=(2026,1,1,0,0,0)

def release_files():
    files=[]
    for path in ROOT.iterdir():
        if path.is_file() and path.name!='SHA256SUMS.txt' and (path.name in ('main.py','README.md','软件功能简介.md','pyproject.toml','.gitignore') or path.suffix in ('.bat','.txt','.spec')):
            files.append(path)
    for directory in ('app','assets','tests','tools','docs','installer','.github'):
        files.extend(path for path in (ROOT/directory).rglob('*')
                     if path.is_file() and not path.is_symlink() and '__pycache__' not in path.parts and path.suffix not in ('.pyc','.tmp') and '.baiduyun.' not in path.name.lower())
    return sorted(files,key=lambda path:path.relative_to(ROOT).as_posix())

def main():
    import sys
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0,str(ROOT))
    from app import __version__
    target=ROOT/'dist'/f'FormulaStudio-V{__version__}-final-source.zip'
    target.parent.mkdir(exist_ok=True)
    hashes=[];files=release_files()
    def entry(name):
        info=ZipInfo(name,STAMP);info.compress_type=ZIP_DEFLATED;return info
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for path in files:
            name=path.relative_to(ROOT).as_posix();data=path.read_bytes()
            archive.writestr(entry(name),data)
            hashes.append(hashlib.sha256(data).hexdigest()+'  '+name)
        archive.writestr(entry('SHA256SUMS.txt'),'\n'.join(hashes)+'\n')
    (ROOT/'SHA256SUMS.txt').write_text('\n'.join(hashes)+'\n',encoding='utf-8')
    with ZipFile(target) as archive:
        if archive.testzip() is not None:raise RuntimeError('发布包完整性检查失败')
        for entry in hashes:
            digest,name=entry.split('  ',1)
            if hashlib.sha256(archive.read(name)).hexdigest()!=digest:raise RuntimeError('发布包校验失败：'+name)
    print(json.dumps({'archive':str(target),'files':len(files),'bytes':target.stat().st_size,
                      'sha256':hashlib.sha256(target.read_bytes()).hexdigest()},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
