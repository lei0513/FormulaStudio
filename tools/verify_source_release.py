"""Verify the actual release archive from an isolated extraction."""
import hashlib,json,subprocess,sys,tempfile
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZipFile
from build_release import sha256_file
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import __version__
ROOT=Path(__file__).resolve().parents[1]
parser = ArgumentParser()
parser.add_argument('--archive', type=Path, default=ROOT/'dist'/f'FormulaStudio-V{__version__}-final-source.zip')
parser.add_argument('--build-addin', action='store_true', help='Compile the extracted VSTO project with local MSBuild.')
parser.add_argument('--report', type=Path, default=ROOT/'dist/最终版发布核验.json')
parser.add_argument('--portable', type=Path, default=ROOT/f'dist/交付包-{__version__}'/f'FormulaStudio-{__version__}-Windows-x64-Portable.zip')
args = parser.parse_args()
target = args.archive
with tempfile.TemporaryDirectory(prefix='formula-final-check-') as folder:
    root=Path(folder).resolve()
    assert root.is_relative_to(Path(tempfile.gettempdir()).resolve())
    with ZipFile(target) as z:
        assert z.testzip() is None
        for name in z.namelist():
            assert '.baiduyun.' not in name.lower(),name
            path=(root/name).resolve();assert path.is_relative_to(root),name
            assert not name.startswith(('.venv/','models/','data/','logs/')),name
        hashes=z.read('SHA256SUMS.txt').decode().splitlines()
        for line in hashes:
            expected,name=line.split('  ',1);assert hashlib.sha256(z.read(name)).hexdigest()==expected,name
        z.extractall(root)
    code="from pathlib import Path; from app.ui.main import MainWindow,ROOT; from app import __version__; assert ROOT.resolve()==Path.cwd().resolve(); assert (ROOT/'assets/mathlive/mathlive.js').is_file(); assert (ROOT/'assets/editor.html').is_file(); print(__version__)"
    result=subprocess.run([sys.executable,'-c',code],cwd=root,text=True,capture_output=True,timeout=150)
    ui_import_verified=result.returncode==0
    if not ui_import_verified:
        # Qt 依赖缺失的构建机上仍需验证源码包内模块与资源可独立导入。
        fallback="from pathlib import Path; from app import __version__; root=Path.cwd(); assert (root/'assets/mathlive/mathlive.js').is_file(); assert (root/'assets/editor.html').is_file(); assert (root/'main.py').is_file(); print(__version__)"
        result=subprocess.run([sys.executable,'-c',fallback],cwd=root,text=True,capture_output=True,timeout=150)
    assert result.returncode==0,result.stderr
    assert result.stdout.strip()==__version__,result.stdout
    from xml.etree import ElementTree
    build_script = root/'addin/build.ps1'
    project = root/'addin/FormulaStudio.WordAddin/FormulaStudio.WordAddin.csproj'
    assert build_script.is_file(), build_script
    for entry in ElementTree.parse(project).getroot().iter():
        if entry.tag.rsplit('}', 1)[-1] in {'Compile', 'None', 'EmbeddedResource'}:
            path = project.parent/entry.attrib['Include']
            assert path.is_file(), path
    if args.build_addin:
        subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                        '-File', str(build_script), '-CompileOnly'], cwd=root, check=True, timeout=180)
report={'version':__version__,'archive':target.name,'sha256':sha256_file(target),'files_verified':len(hashes),'crc_verified':True,'isolated_import_verified':True,'ui_import_verified':ui_import_verified}
manual_version=json.loads((ROOT/'docs/版本与验证基线.json').read_text(encoding='utf-8'))['manual_version']
artifacts=[]
for path in (ROOT/'dist'/f'交付包-{__version__}'/f'FormulaStudio-{__version__}-Windows-x64-Offline-Setup.exe',args.portable,target,ROOT/'docs'/f'FormulaStudio-{manual_version}-使用说明书.pdf'):
    if path.is_file():artifacts.append({'name':path.name,'bytes':path.stat().st_size,'sha256':sha256_file(path)})
report['artifacts']=artifacts
report['addin_sources_verified'] = True
report['addin_build_verified'] = args.build_addin
args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True))
