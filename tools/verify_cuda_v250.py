"""V2.5.0 CUDA verification: run the real app OCR path on CPU and CUDA."""
import json,os,sys,time
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import onnxruntime as ort
from PIL import Image
from app.ocr import service

report={'onnxruntime':ort.__version__,'providers':ort.get_available_providers(),'cuda_ready':service.cuda_ready(),'runs':{}}
smoke=root/'assets/ocr-smoke.png'
for device in ('cpu','cuda'):
    service.clear_notices()
    service._CACHE.clear()
    started=time.perf_counter()
    text=service.recognize(Image.open(smoke),device,str(root/'models'))
    elapsed=round(time.perf_counter()-started,3)
    cached=next(iter(service._CACHE.values()))
    report['runs'][device]={'latex':text,'seconds':elapsed,'encoder_providers':cached[1].get_providers(),'decoder_providers':cached[2].get_providers(),'notices':service.pop_notices()}

service.clear_notices();service._CACHE.clear()
started=time.perf_counter()
rows=service.recognize_many(Image.open(root/'tests/fixtures/three_formulas.png'),'cuda',str(root/'models'))
report['multiline_cuda']={'seconds':round(time.perf_counter()-started,3),'rows':[r['latex'] for r in rows],'notices':service.pop_notices()}
report['passed']=report['runs']['cuda']['encoder_providers'][0]=='CUDAExecutionProvider' and report['runs']['cuda']['latex']==report['runs']['cpu']['latex'] and len(rows)==3
target=root/'docs/V2.5.0-CUDA实测.json'
target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
sys.exit(0 if report['passed'] else 1)
