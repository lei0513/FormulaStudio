"""Create and verify a portable release, including every installed file."""
import hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1];source=root/'dist/FormulaStudio'
sys.path.insert(0,str(root))
from app import __version__
target=root/'dist/交付包'/f'FormulaStudio-{__version__}-Windows-x64-Portable.zip'
target.parent.mkdir(exist_ok=True)
files=sorted(p for p in source.rglob('*') if p.is_file())
with ZipFile(target,'w',ZIP_DEFLATED,compresslevel=4) as z:
    for p in files:z.write(p,'FormulaStudio/'+p.relative_to(source).as_posix())
with ZipFile(target) as z:
    assert z.testzip() is None
    for entry in (source/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        digest,name=entry.split('  ',1)
        assert hashlib.sha256(z.read('FormulaStudio/'+name)).hexdigest()==digest,name
print(json.dumps({'files':len(files),'bytes':target.stat().st_size,'crc_and_hash_verified':True}))
