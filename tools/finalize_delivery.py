"""Collect documented release artifacts and verify a top-level hash manifest.

All product file names come from ``app.__version__``; the verification baseline
is declared in ``docs/版本与验证基线.json`` so a version bump can never silently
reuse older Word/installer evidence.
"""
import hashlib,json,shutil,subprocess,sys
from argparse import ArgumentParser
from pathlib import Path

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from app import __version__

parser = ArgumentParser()
parser.add_argument('--build-addin', action='store_true', help='Compile the VSTO project from the extracted source archive.')
parser.add_argument('--portable', type=Path, default=root/f'dist/交付包-{__version__}'/f'FormulaStudio-{__version__}-Windows-x64-Portable.zip')
args = parser.parse_args()
target=root/f'dist/交付包-{__version__}'
target.mkdir(parents=True,exist_ok=True)
assert (target/f'FormulaStudio-{__version__}-Windows-x64-Offline-Setup.exe').is_file(), '请先生成本版安装器'
baseline=json.loads((root/'docs/版本与验证基线.json').read_text(encoding='utf-8'))
assert baseline['product_version']==__version__,f'验证基线声明的产品版本 {baseline["product_version"]} 与 app.__version__ {__version__} 不一致'
verified=baseline['verified_version']
manual=baseline['manual_version']

installation=json.loads((root/'docs/安装卸载实测.json').read_text(encoding='utf-8'))
assert all(installation.get(key) for key in ('installed','installed_exe_passed','executable_removed','user_data_retained')) and installation.get('uninstall_exit')==0
assert f'-{verified}-' in installation['installer'],f'安装卸载实测来自 {installation["installer"]}，与验证基线 {verified} 不一致'

zoom_versions={}
for label in ('正式EXE完整自测','安装版完整自测','EXE缩放125','EXE缩放150'):
    report=json.loads((root/'docs'/f'{label}.json').read_text(encoding='utf-8'))
    assert report['passed'],label
    if label in ('正式EXE完整自测','安装版完整自测'):
        assert report['version']==verified,f'{label} 的版本 {report["version"]} 与验证基线 {verified} 不一致'
        assert report.get('model')=='pix2text',label
    else:
        zoom_versions[label]=report['version']

subprocess.run([sys.executable,str(root/'tools/build_release.py')],check=True,cwd=root)
verify_command = [sys.executable,str(root/'tools/verify_source_release.py'),'--portable',str(args.portable.resolve(strict=True)),'--report',str(root/'dist'/f'V{__version__}-发布核验.json')]
if args.build_addin:
    verify_command.append('--build-addin')
subprocess.run(verify_command,check=True,cwd=root)

pdf=root/'docs'/f'FormulaStudio-{manual}-使用说明书.pdf'
for source in (root/'dist'/f'FormulaStudio-V{__version__}-final-source.zip',
               root/'dist'/f'V{__version__}-发布核验.json',pdf,
               root/'docs/独立软件兼容性与交付报告.md',
               root/'docs/版本与验证基线.json'):
    assert source.is_file(),f'缺少交付文件：{source}'
    shutil.copy2(source,target/source.name)

verification_note='本版已完成上述实测。' if verified==__version__ else '本版专项实测范围见交付报告。'
(target/'开始使用.txt').write_text(f'''Formula Studio V{__version__} 独立软件交付版
作者：ZJL    EMail：zjlchn@qq.com

建议先完整解压便携包试用。安装器为 FormulaStudio-{__version__}-Windows-x64-Offline-Setup.exe。
无需安装 Python 或下载模型。默认按当前用户安装，安装后从开始菜单启动。
Word 的“公式”选项卡提供公式插入与选区转换，三个命令名称上方各有公式图标。
图片及截图识别在桌面版完成。桌面版打开时，Word 引擎会把同一截图快捷键交给桌面版处理。
图片公式识别使用内置 Pix2Text 模型；识别页或系统设置中可选择 CPU / CUDA。
CUDA 识别需要 NVIDIA 显卡与 527.41 以上驱动（建议 570 及以上），不满足时自动使用 CPU。
CUDA 12 运行库与 cuDNN 9 已随安装包提供，无需另装 CUDA Toolkit。
截图快捷键 Ctrl+Alt+Z：隐藏主窗口后拖选区域，松开鼠标自动识别。
若该组合键被其他软件占用，首次启动会提示进入系统设置：可改用其他组合键，或勾选“强制占用”。

便携版：完整解压 {args.portable.name}，双击 FormulaStudio/FormulaStudio.exe。
请保留同目录的 _internal 和 models，不要只复制一个 EXE。

设置、草稿和日志：%LOCALAPPDATA%/FormulaStudio，卸载保留用户数据。
Word 原生公式需要本机合法安装的 Office 转换组件；可在系统设置中诊断。
首次启动编辑组件与识别模型可能稍慢。OCR 结果请结合原图人工核对。

目标：Windows 10（2004+）/11 x64、Word 2013+。
实测：Windows 10 22H2 与 Word 2013；其他系统和 Office 版本尚未逐一实测。
请阅读同目录 PDF 使用说明书和兼容性报告。

版本说明：交付包为 V{__version__}；最近一次完成 Word 与安装卸载实测的版本为
V{verified}，{verification_note}同目录 PDF 使用说明书为 V{manual} 版，
程序内 HTML 说明书已同步为 V{__version__}，详见“版本与验证基线.json”。

程序和安装器尚未数字签名。加载项清单为自签名。
本机已有安装或加载项注册，未覆盖现有环境。安装卸载及加载项实测待完成。
本次 CUDA 测试实际回退 CPU。分类菜单请点击展开，旧悬停测试未通过。
Pix2Text-MFR-1.5 模型卡标注 MIT；再分发或商业使用前请核对随包第三方许可。
第三方许可保存在安装目录 THIRD_PARTY_NOTICES。

SHA256SUMS.txt 用于核对交付文件完整性。源码包另含逐文件哈希及重建脚本。
''',encoding='utf-8-sig')

entries=[]
for p in sorted(target.iterdir()):
    if p.is_file() and p.name!='SHA256SUMS.txt' and p.suffix!='.partial' and '.baiduyun.' not in p.name.lower():
        with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        entries.append(digest+'  '+p.name)
(target/'SHA256SUMS.txt').write_text('\n'.join(entries)+'\n',encoding='utf-8')
for line in entries:
    expected,name=line.split('  ',1)
    with (target/name).open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==expected,name
print(json.dumps({'delivery':str(target),'product_version':__version__,'verified_version':verified,'manual_version':manual,
                  'zoom_record_versions':zoom_versions,'hashes_verified':len(entries),
                  'files':[{'name':p.name,'bytes':p.stat().st_size} for p in sorted(target.iterdir()) if p.is_file() and '.baiduyun.' not in p.name.lower()]},ensure_ascii=True))
