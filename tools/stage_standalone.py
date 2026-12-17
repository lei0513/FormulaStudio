"""Add offline models, manual and inventories to the generated app folder."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
target=Path(os.environ.get('FORMULA_STUDIO_DIST', root/'dist/FormulaStudio')).resolve()
sys.path.insert(0,str(root))
from app import __version__
manual_version=json.loads((root/'docs/版本与验证基线.json').read_text(encoding='utf-8'))['manual_version']
assert (target/'FormulaStudio.exe').is_file(),'Build the EXE first'
shutil.copytree(root/'models',target/'models',dirs_exist_ok=True,ignore=shutil.ignore_patterns('.cache','*.lock','*.partial','__pycache__'))
shutil.copy2(root/'assets/help/index.html',target/'使用说明书.html')
shutil.copy2(root/'docs'/f'FormulaStudio-{manual_version}-使用说明书.pdf',target/'使用说明书.pdf')
subprocess.run([sys.executable,str(root/'tools/collect_notices.py')],check=True,cwd=root,
               env=dict(os.environ, FORMULA_STUDIO_DIST=str(target)))
manifest=[]
for path in sorted(target.rglob('*')):
    if path.is_file() and path.name!='SHA256SUMS.txt':
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        manifest.append(digest.hexdigest()+'  '+path.relative_to(target).as_posix())
(target/'SHA256SUMS.txt').write_text('\n'.join(manifest)+'\n',encoding='utf-8')
print(json.dumps({'files':len(manifest),'bytes':sum(p.stat().st_size for p in target.rglob('*') if p.is_file())}))
