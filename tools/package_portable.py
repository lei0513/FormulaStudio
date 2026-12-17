"""Create and verify a portable release, including every installed file."""
import hashlib,json,os,sys
from argparse import ArgumentParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
source=Path(os.environ.get('FORMULA_STUDIO_DIST', root/'dist/FormulaStudio'))
sys.path.insert(0,str(root))
from app import __version__
parser = ArgumentParser()
parser.add_argument('--output', type=Path, default=root/f'dist/交付包-{__version__}'/f'FormulaStudio-{__version__}-Windows-x64-Portable.zip')
target = parser.parse_args().output
target.parent.mkdir(exist_ok=True)
manifest = {}
for entry in (source/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    digest, name = entry.split('  ', 1)
    manifest[name] = digest
files = [source/name for name in sorted(manifest)]
with NamedTemporaryFile(dir=target.parent, prefix=target.stem+'-', suffix='.partial', delete=False) as stream:
    staged = Path(stream.name)
try:
    with ZipFile(staged, 'w', ZIP_DEFLATED, compresslevel=4) as archive:
        for path in (*files, source/'SHA256SUMS.txt'):
            archive.write(path, 'FormulaStudio/' + path.relative_to(source).as_posix())
    with ZipFile(staged) as archive:
        for name, digest in manifest.items():
            with archive.open('FormulaStudio/' + name) as entry:
                assert hashlib.file_digest(entry, 'sha256').hexdigest() == digest, name
        assert archive.read('FormulaStudio/SHA256SUMS.txt') == (source/'SHA256SUMS.txt').read_bytes()
except BaseException:
    staged.unlink(missing_ok=True)
    raise
try:
    staged.replace(target)
except OSError as exc:
    raise OSError(f'已校验的便携包位于 {staged}，无法替换 {target}') from exc
print(json.dumps({'files':len(files)+1,'bytes':target.stat().st_size,'crc_and_hash_verified':True}))
