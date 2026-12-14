"""Run the actual EXE with an isolated data directory and no developer PATH."""
import argparse,json,os,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--exe',type=Path,default=root/'dist/FormulaStudio/FormulaStudio.exe');parser.add_argument('--name',default='EXE完整自测');parser.add_argument('--no-ocr',action='store_true');parser.add_argument('--no-word',action='store_true');parser.add_argument('--cuda',action='store_true');parser.add_argument('--scale',choices=['1','1.25','1.5']);args=parser.parse_args()
data=root/'build/compatibility-data'/args.name;data.mkdir(parents=True,exist_ok=True)
temp=data/'temp';temp.mkdir(parents=True,exist_ok=True)
output=(root/'docs'/(args.name+'.json')).resolve()
output.unlink(missing_ok=True)
env=os.environ.copy();env['FORMULA_STUDIO_DATA_DIR']=str(data.resolve());env['TEMP']=str(temp.resolve());env['TMP']=str(temp.resolve());env['PATH']=env.get('WINDIR','C:/Windows')+'/System32;'+env.get('WINDIR','C:/Windows');env.pop('PYTHONPATH',None);env.pop('PYTHONHOME',None)
env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',NO_ALBUMENTATIONS_UPDATE='1')
if args.scale:env['QT_SCALE_FACTOR']=args.scale
command=[str(args.exe.resolve()),'--self-test',str(output)]
if not args.no_ocr:command.append('--test-ocr')
if args.cuda:command.append('--test-cuda')
if not args.no_word:command.append('--test-word')
started=time.monotonic()
result=subprocess.run(command,cwd=data,env=env,timeout=240)
assert output.is_file(),f'EXE did not write test report (exit {result.returncode})'
report=json.loads(output.read_text(encoding='utf-8'));print(json.dumps({'exit_code':result.returncode,'seconds':round(time.monotonic()-started,2),'report':str(output),'passed':report.get('passed'),'error':report.get('error')},ensure_ascii=True))
report['test_launch']={'working_directory':str(data),'path':env['PATH'],'developer_python_paths_removed':True,'hub_offline':True,'qt_scale_factor':env.get('QT_SCALE_FACTOR','system default')}
output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if result.returncode or not report.get('passed'):raise SystemExit(1)
