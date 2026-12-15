"""Install into an isolated Unicode path, test the EXE, then uninstall."""
import json,os,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from app import __version__
setup=root/'dist/交付包'/f'FormulaStudio-{__version__}-Windows-x64-Offline-Setup.exe'
target=root/'build/兼容性测试/安装 目录 & Unicode'
assert target.resolve().is_relative_to((root/'build').resolve())
assert not target.exists(),'Refusing to overwrite an existing installation test'
name='安装版完整自测'
data=root/'build/compatibility-data'/name
data.mkdir(parents=True,exist_ok=True)
sentinel=data/'保留测试.txt';sentinel.write_text('用户设置与草稿保留验证',encoding='utf-8')
logs=root/'logs';report={'installer':setup.name,'install_path':str(target),'per_user':True}
start=time.monotonic()
installed=False
try:
    result=subprocess.run([str(setup),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/TASKS=',f'/DIR={target}','/GROUP=Formula Studio Compatibility Test',f'/LOG={logs / "installer-install.log"}'],timeout=600)
    assert result.returncode==0,result.returncode
    installed=(target/'FormulaStudio.exe').is_file();assert installed
    report['installed']=True
    assert (target/'使用说明书.pdf').is_file()
    assert (target/'models/pix2text/encoder_model.onnx').is_file()
    subprocess.run([sys.executable,str(root/'tools/test_frozen.py'),'--exe',str(target/'FormulaStudio.exe'),'--name',name],check=True,timeout=300)
    report['installed_exe_passed']=True
finally:
    if installed:
        result=subprocess.run([str(target/'unins000.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',f'/LOG={logs / "installer-uninstall.log"}'],timeout=300)
        report['uninstall_exit']=result.returncode
        report['executable_removed']=not (target/'FormulaStudio.exe').exists()
        report['user_data_retained']=sentinel.read_text(encoding='utf-8')=='用户设置与草稿保留验证'
    report['seconds']=round(time.monotonic()-start,2)
    (root/'docs/安装卸载实测.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
assert report.get('installed_exe_passed') and report.get('uninstall_exit')==0 and report.get('executable_removed') and report.get('user_data_retained'),report
print(json.dumps(report,ensure_ascii=True))
