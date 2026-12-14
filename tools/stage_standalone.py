"""Add offline models, manual and inventories to the generated app folder."""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];target=root/'dist/FormulaStudio'
assert (target/'FormulaStudio.exe').is_file(),'Build the EXE first'
shutil.copytree(root/'models',target/'models',dirs_exist_ok=True,ignore=shutil.ignore_patterns('.cache','*.lock','*.partial','__pycache__'))
shutil.copy2(root/'assets/help/index.html',target/'使用说明书.html')
shutil.copy2(root/'docs/FormulaStudio-2.5.0-使用说明书.pdf',target/'使用说明书.pdf')
subprocess.run([sys.executable,str(root/'tools/collect_notices.py')],check=True,cwd=root)
manifest=[]
for path in sorted(target.rglob('*')):
    if path.is_file() and path.name!='SHA256SUMS.txt':
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        manifest.append(digest.hexdigest()+'  '+path.relative_to(target).as_posix())
(target/'SHA256SUMS.txt').write_text('\n'.join(manifest)+'\n',encoding='utf-8')
print(json.dumps({'files':len(manifest),'bytes':sum(p.stat().st_size for p in target.rglob('*') if p.is_file())}))
