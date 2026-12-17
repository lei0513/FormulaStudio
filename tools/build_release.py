"""Build a source release without environments, user data, logs or weights."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
# Fixed archive timestamp keeps the release byte-identical between rebuilds.
STAMP=(2026,1,1,0,0,0)

def sha256_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def release_files():
    files=[]
    for path in ROOT.iterdir():
        if path.is_file() and path.name!='SHA256SUMS.txt' and (path.name in ('main.py','README.md','软件功能简介.md','pyproject.toml','.gitignore') or path.suffix in ('.bat','.txt','.spec')):
            files.append(path)
    for directory in ('app','assets','tests','tools','docs','installer','.github','spec','tasks'):
        files.extend(path for path in (ROOT/directory).rglob('*')
                     if path.is_file() and not path.is_symlink() and '__pycache__' not in path.parts and path.suffix not in ('.pyc','.tmp') and '.baiduyun.' not in path.name.lower())
    # Include the VSTO project sources and build script, without local outputs or signing keys.
    addin = ROOT/'addin'
    for path in addin.rglob('*'):
        relative = path.relative_to(addin)
        if (path.is_file() and not path.is_symlink()
                and not {'bin', 'obj', '.vs'}.intersection(relative.parts)
                and path.suffix.lower() in {'.cs', '.csproj', '.xml', '.ps1', '.png'}
                and '.baiduyun.' not in path.name.lower()):
            files.append(path)
    return sorted(files,key=lambda path:path.relative_to(ROOT).as_posix())

def build_release(target, manifest=None):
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
    if manifest is not None:
        manifest.write_text('\n'.join(hashes)+'\n',encoding='utf-8')
    with ZipFile(target) as archive:
        if archive.testzip() is not None:raise RuntimeError('发布包完整性检查失败')
        for entry in hashes:
            digest,name=entry.split('  ',1)
            if hashlib.sha256(archive.read(name)).hexdigest()!=digest:raise RuntimeError('发布包校验失败：'+name)
    return {'archive':str(target),'files':len(files),'bytes':target.stat().st_size,
            'sha256':sha256_file(target)}

def main():
    import sys
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0,str(ROOT))
    from app import __version__
    target=ROOT/'dist'/f'FormulaStudio-V{__version__}-final-source.zip'
    print(json.dumps(build_release(target, ROOT/'SHA256SUMS.txt'),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
