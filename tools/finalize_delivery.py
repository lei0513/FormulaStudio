"""Collect documented release artifacts and verify a top-level hash manifest."""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];target=root/'dist/交付包'
installation=json.loads((root/'docs/安装卸载实测.json').read_text(encoding='utf-8'))
assert all(installation.get(key) for key in ('installed','installed_exe_passed','executable_removed','user_data_retained')) and installation.get('uninstall_exit')==0
for label in ('正式EXE完整自测','安装版完整自测','EXE缩放125','EXE缩放150'):
    report=json.loads((root/'docs'/f'{label}.json').read_text(encoding='utf-8'))
    assert report['passed'] and report['version']=='2.5.0',label
    if label in ('正式EXE完整自测','安装版完整自测'):
        assert report.get('model')=='pix2text',label
for tool in ('build_release.py','verify_source_release.py'):
    subprocess.run([sys.executable,str(root/'tools'/tool)],check=True,cwd=root)
for source in (root/'dist/FormulaStudio-V2.5.0-final-source.zip',root/'dist/最终版发布核验.json',root/'docs/FormulaStudio-2.5.0-使用说明书.pdf',root/'docs/独立软件兼容性与交付报告.md'):
    shutil.copy2(source,target/source.name)
(target/'开始使用.txt').write_text('''Formula Studio V2.5.0 独立软件最终版
作者：ZJL    EMail：zjlchn@qq.com

推荐：运行 FormulaStudio-2.5.0-Windows-x64-Offline-Setup.exe。
无需安装 Python 或下载模型。默认按当前用户安装，安装后从开始菜单启动。
图片公式识别使用内置 Pix2Text 模型；识别页或系统设置中可选择 CPU / CUDA。

便携版：完整解压 Portable.zip，双击 FormulaStudio/FormulaStudio.exe。
请保留同目录的 _internal 和 models，不要只复制一个 EXE。

设置、草稿和日志：%LOCALAPPDATA%/FormulaStudio，卸载保留用户数据。
Word 原生公式需要本机合法安装的 Office 转换组件；可在系统设置中诊断。
首次启动编辑组件与识别模型可能稍慢。OCR 结果请结合原图人工核对。

目标：Windows 10（2004+）/11 x64、Word 2013+。
实测：Windows 10 22H2 与 Word 2013；其他系统和 Office 版本尚未逐一实测。
请阅读同目录 PDF 使用说明书和兼容性报告。

程序和安装器尚未数字签名。
Pix2Text-MFR-1.5 模型卡标注 MIT；再分发或商业使用前请核对随包第三方许可。
第三方许可保存在安装目录 THIRD_PARTY_NOTICES。

SHA256SUMS.txt 用于核对交付文件完整性。源码包另含逐文件哈希及重建脚本。
''',encoding='utf-8-sig')
entries=[]
for p in sorted(target.iterdir()):
    if p.is_file() and p.name!='SHA256SUMS.txt' and '.baiduyun.' not in p.name.lower():
        with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        entries.append(digest+'  '+p.name)
(target/'SHA256SUMS.txt').write_text('\n'.join(entries)+'\n',encoding='utf-8')
for line in entries:
    expected,name=line.split('  ',1)
    with (target/name).open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==expected,name
print(json.dumps({'delivery':str(target),'hashes_verified':len(entries),'files':[{'name':p.name,'bytes':p.stat().st_size} for p in sorted(target.iterdir()) if p.is_file() and '.baiduyun.' not in p.name.lower()]},ensure_ascii=True))
