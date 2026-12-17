"""Preserve installed third-party license files beside the packaged app."""
import importlib.metadata as md,json,os,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
target=Path(os.environ.get('FORMULA_STUDIO_DIST', root/'dist/FormulaStudio'))/'THIRD_PARTY_NOTICES'
target.mkdir(parents=True,exist_ok=True)
items=[]
for dist in md.distributions():
    name=dist.metadata.get('Name','unknown');files=[]
    for entry in dist.files or []:
        label=Path(str(entry)).name.lower()
        if not any(token in label for token in ('license','licence','copying','notice')) and '/licenses/' not in str(entry).replace('\\','/').lower():continue
        source=Path(dist.locate_file(entry))
        if not source.is_file() or source.stat().st_size>2_000_000:continue
        parts=Path(str(entry)).parts
        relative=Path(name)/Path(*parts) if '..' not in parts else Path(name)/Path(str(entry)).name
        destination=target/relative;destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,destination);files.append(str(relative))
    items.append({'name':name,'version':dist.version,'license_files':files,'license_metadata':dist.metadata.get('License',''),'project_url':dist.metadata.get('Home-page','')})
(target/'installed-component-inventory.json').write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding='utf-8')
shutil.copy2(root/'assets/mathlive/LICENSE.txt',target/'MathLive-LICENSE.txt')
shutil.copy2(root/'assets/mathlive/PATCHES.md',target/'MathLive-PATCHES.md')
shutil.copytree(root/'assets/licenses',target/'models',dirs_exist_ok=True)
print('Preserved notices for',len(items),'installed distributions (inventory may include build-only dependencies)')
