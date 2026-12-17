"""Start the source engine, exercise the pipe protocol, then shut it down.

Usage: python tools/verify_engine_pipe.py [--ocr]
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from app.service import pipe,protocol


def main():
    report={}
    with tempfile.TemporaryDirectory() as folder:
        data=Path(folder)/'data';data.mkdir()
        name=pipe.default_pipe_name()+'-verify-'+uuid.uuid4().hex
        environment=os.environ.copy()
        environment['FORMULA_STUDIO_DATA_DIR']=str(data)
        environment['QT_QPA_PLATFORM']='offscreen'
        log_path=data/'engine.log'
        log=log_path.open('wb')
        start=time.monotonic()
        process=subprocess.Popen([sys.executable,str(root/'main.py'),'--engine','--pipe',name],
                                 cwd=str(root),env=environment,stdout=log,stderr=subprocess.STDOUT)
        try:
            client=pipe.PipeClient(name,connect_timeout=30)
            report['startup_seconds']=round(time.monotonic()-start,2)
            hello=client.request('hello',{'word':{'version':'15.0','bitness':'x64','locale':'zh-CN'}},timeout=15)
            report['hello']=hello
            assert hello['protocol']==protocol.PROTOCOL_VERSION,hello
            report['ping']=client.request('ping',{},timeout=5)
            converted=client.request('convert.to_mathml',{'formulas':['x^{2}+1','\\frac{1}{2}']},timeout=15)
            assert '<math' in converted['blocks'][0]['mathml'],converted
            report['mathml_blocks']=len(converted['blocks'])
            omml=client.request('convert.to_omml',{'formulas':['a+b']},timeout=15)['blocks'][0]['omml']
            report['omml_ok']='oMath' in omml
            latex=client.request('convert.from_omml',{'omml':omml},timeout=15)['latex']
            report['omml_to_latex']=latex
            client.request('draft.save',{'slot':'editing','text':'x^2'},timeout=5)
            assert client.request('draft.load',{'slot':'editing'},timeout=5)['text']=='x^2'
            report['draft_ok']=True
            report['settings_device']=client.request('settings.get',{},timeout=5)['values']['device']
            if '--ocr' in sys.argv:
                image=root/'assets/ocr-smoke.png'
                ipc=data/'ipc';ipc.mkdir(exist_ok=True)
                target=ipc/'smoke.png';target.write_bytes(image.read_bytes())
                try:
                    result=client.request('ocr.recognize',{'image_path':str(target),'multi':False},timeout=180)
                    report['ocr_latex']=result['blocks'][0]['latex']
                except pipe.RemoteError as exc:
                    report['ocr_error']=str(exc)
                    if '缺少 OCR 依赖' not in str(exc):
                        raise
                    report['ocr_skipped']=True
            client.request('engine.shutdown',{},timeout=5)
            client.close()
            code=process.wait(timeout=60)
            report['engine_exit']=code
            assert code==0,code
        except Exception:
            report['ok']=False
            log.close()
            report['engine_log']=log_path.read_text(encoding='utf-8',errors='replace')[-4000:]
            raise
        finally:
            if process.poll() is None:
                process.kill();process.wait(10)
            if not log.closed:log.close()
    report['ok']=True
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    sys.exit(main())
