"""Local-only OCR adapter for the bundled Pix2Text model. Model deployment is a separate explicit operation."""
import os
import threading
from pathlib import Path
from PIL import Image, ImageOps

MODEL='pix2text'
_CACHE={}
_CUDA_FALLBACKS=set()
_NOTICES=[]
_PRELOADED=False
_LOAD_LOCK=threading.Lock()
os.environ.setdefault('NO_ALBUMENTATIONS_UPDATE','1')
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ.setdefault('TRANSFORMERS_OFFLINE','1')

def _reason(exc):
    lines=[line.strip() for line in str(exc).strip().splitlines() if line.strip()]
    return (lines[0] if lines else type(exc).__name__)[:200]

def _notice(text):
    if text and text not in _NOTICES:_NOTICES.append(text)

def clear_notices():_NOTICES.clear()

def pop_notices():
    notices=list(_NOTICES);_NOTICES.clear();return notices

def _preload_cuda():
    """Load the CUDA 12 / cuDNN 9 DLLs shipped by the nvidia pip wheels once."""
    global _PRELOADED
    if _PRELOADED:return
    _PRELOADED=True
    import onnxruntime as ort
    preload=getattr(ort,'preload_dlls',None)
    if preload is None:return
    try:preload(directory='')
    except (OSError,RuntimeError):pass

def _cuda_dlls_ready():
    """The GPU wheel lists CUDAExecutionProvider even when its DLLs are absent."""
    import ctypes,sys
    if sys.platform!='win32':return True,None
    for name in ('cudart64_12.dll','cublas64_12.dll','cudnn64_9.dll'):
        try:ctypes.CDLL(name)
        except OSError:return False,name
    return True,None

def cuda_ready():
    """Probe whether this ONNX Runtime build can really run on CUDA."""
    try:import onnxruntime as ort
    except ImportError:return False,'缺少 ONNX Runtime 依赖'
    _preload_cuda()
    if 'CUDAExecutionProvider' not in ort.get_available_providers():return False,f'当前 ONNX Runtime 未提供 CUDAExecutionProvider（{ort.__version__}）'
    ready,missing=_cuda_dlls_ready()
    if not ready:return False,f'缺少 CUDA 12.8 / cuDNN 9 运行库（{missing}）'
    return True,f'ONNX Runtime {ort.__version__}'

def resolve_device(device):
    """Use CPU with a visible notice when the requested CUDA runtime is missing."""
    if device!='cuda':return device
    ready,detail=cuda_ready()
    if ready:return device
    _notice(f'{detail}，已自动改用 CPU；如需 GPU 识别，请安装 onnxruntime-gpu')
    return 'cpu'

def _onnx_sessions(folder,device):
    import onnxruntime as ort
    if device=='cuda':
        _preload_cuda()
        try:
            encoder=ort.InferenceSession(str(folder/'encoder_model.onnx'),providers=['CUDAExecutionProvider'])
            decoder=ort.InferenceSession(str(folder/'decoder_model.onnx'),providers=['CUDAExecutionProvider'])
            if all('CUDAExecutionProvider' in session.get_providers() for session in (encoder,decoder)):
                return (encoder,decoder),'cuda'
            _notice('CUDA 执行提供器未启用，已自动改用 CPU')
        except Exception as exc:_notice(f'CUDA 执行提供器初始化失败，已自动改用 CPU：{_reason(exc)}')
    encoder=ort.InferenceSession(str(folder/'encoder_model.onnx'),providers=['CPUExecutionProvider'])
    decoder=ort.InferenceSession(str(folder/'decoder_model.onnx'),providers=['CPUExecutionProvider'])
    return (encoder,decoder),'cpu'

def normalize_image(image):
    if image.width*image.height>40_000_000:raise ValueError('图片超过 4000 万像素，请裁剪后再试')
    image=ImageOps.exif_transpose(image)
    if image.mode in ('RGBA','LA') or 'transparency' in image.info:
        rgba=image.convert('RGBA');white=Image.new('RGBA',rgba.size,'white')
        return Image.alpha_composite(white,rgba).convert('RGB')
    return image.convert('RGB')

def segment_image(image, gap=None):
    """Split separated formula rows, scaling the gap to visible glyph height."""
    gray=ImageOps.grayscale(normalize_image(image))
    if gray.width*gray.height>40_000_000: raise ValueError('图片超过 4000 万像素，请裁剪后再试')
    try:
        import numpy as np
    except ImportError:
        return _segment_boxes(gray.load(),gray.width,gray.height,gap)
    ink=np.asarray(gray)<200
    occupied=np.flatnonzero(ink.sum(axis=1)>=2)
    if occupied.size==0:return []
    if gap is None:gap=_estimated_gap(occupied)
    boxes=[];start=0
    for stop in [*np.flatnonzero(np.diff(occupied)>gap).tolist(),occupied.size-1]:
        top=int(occupied[start]);bottom=int(occupied[stop])
        columns=np.flatnonzero(ink[top:bottom+1].any(axis=0))
        boxes.append((max(0,int(columns[0])-8),max(0,top-8),min(gray.width,int(columns[-1])+9),min(gray.height,bottom+9)))
        start=stop+1
    return boxes

def _estimated_gap(occupied):
    """Estimate text size from contiguous ink bands, excluding thin fraction bars."""
    from statistics import median
    bands=[];start=previous=int(occupied[0])
    for value in occupied[1:].tolist():
        if value-previous>1:
            if previous-start+1>=3:bands.append(previous-start+1)
            start=value
        previous=value
    if previous-start+1>=3:bands.append(previous-start+1)
    return max(6,round(median(bands)*0.8)) if bands else 6

def _segment_boxes(px,width,height,gap):
    """Pure-Python fallback for environments without NumPy."""
    occupied=[y for y in range(height) if sum(px[x,y]<200 for x in range(width))>=2]
    if not occupied:return []
    if gap is None:
        from statistics import median
        bands=[];a=b=occupied[0]
        for y in occupied[1:]:
            if y-b>1:
                if b-a+1>=3:bands.append(b-a+1)
                a=y
            b=y
        if b-a+1>=3:bands.append(b-a+1)
        gap=max(6,round(median(bands)*0.8)) if bands else 6
    groups=[];start=last=occupied[0]
    for y in occupied[1:]:
        if y-last>gap:groups.append((start,last));start=y
        last=y
    groups.append((start,last))
    boxes=[]
    for a,b in groups:
        xs=[x for x in range(width) if any(px[x,y]<200 for y in range(a,b+1))]
        boxes.append((max(0,min(xs)-8),max(0,a-8),min(width,max(xs)+9),min(height,b+9)))
    return boxes

def _load(device, folder):
    from transformers import TrOCRProcessor
    processor=TrOCRProcessor.from_pretrained(str(folder),local_files_only=True)
    (encoder,decoder),device=_onnx_sessions(folder,device)
    import json
    config=json.loads((folder/'config.json').read_text())
    return processor,encoder,decoder,config,device

def _sessions(device, model_dir):
    root=Path(model_dir).resolve()
    if device not in ('cpu','cuda'): raise ValueError('设备应为 cpu 或 cuda')
    folder=root/MODEL
    if not (folder/'config.json').exists():
        from app.runtime import default_model_dir
        raise RuntimeError(f'{MODEL} 本地模型未部署。指定目录：{folder}；默认目录：{default_model_dir()/MODEL}。请运行“下载识别模型.bat”下载模型，或在“系统设置”中指定包含 pix2text 模型的目录。')
    try:
        root_key = str(root)
        with _LOAD_LOCK:
            if device == 'cuda' and root_key in _CUDA_FALLBACKS and ('cpu', root_key) in _CACHE:
                _notice('CUDA 会话不可用，已自动改用 CPU')
                return 'cpu', _CACHE['cpu', root_key]
            resolved = resolve_device(device)
            key = resolved, root_key
            if key not in _CACHE:
                processor, encoder, decoder, config, actual = _load(resolved, folder)
                key = actual, root_key
                _CACHE[key] = (processor, encoder, decoder, config)
                if resolved == 'cuda' and actual == 'cpu':
                    _CUDA_FALLBACKS.add(root_key)
            return key[0], _CACHE[key]
    except ImportError as exc: raise RuntimeError('缺少 OCR 依赖，请安装 requirements-ocr.txt：'+str(exc)) from exc

def prepare(device='cpu',model_dir='models'):
    """Load the processor and ONNX sessions without running an inference."""
    return _sessions(device, model_dir)[0]

def unload():
    """Release cached sessions so an idle engine gives its memory back."""
    with _LOAD_LOCK:
        _CACHE.clear()
        _CUDA_FALLBACKS.clear()

def recognize(image,device='cpu',model_dir='models'):
    _, (processor, encoder, decoder, config) = _sessions(device, model_dir)
    try:
        rgb=normalize_image(image)
        import numpy as np
        pixels=processor(images=rgb,return_tensors='np').pixel_values.astype(np.float32)
        hidden=encoder.run(None,{'pixel_values':pixels})[0]
        ids=np.array([[config['decoder_start_token_id']]],dtype=np.int64)
        for _ in range(1023):
            logits=decoder.run(None,{'input_ids':ids,'encoder_hidden_states':hidden})[0]
            token=int(logits[0,-1].argmax())
            if token==config['eos_token_id']:break
            ids=np.concatenate([ids,np.array([[token]],dtype=np.int64)],axis=1)
        else:raise RuntimeError('公式超过模型长度限制，请裁剪后重新识别')
        return processor.batch_decode(ids,skip_special_tokens=True)[0]
    except ImportError as exc: raise RuntimeError('缺少 OCR 依赖，请安装 requirements-ocr.txt：'+str(exc)) from exc

def recognize_many(image,device,model_dir):
    image=normalize_image(image)
    boxes=segment_image(image)
    if not boxes:raise ValueError('图片中未找到公式内容，请检查截图区域')
    results=[]
    for i,box in enumerate(boxes,1):
        try:latex=recognize(image.crop(box),device,model_dir)
        except Exception as exc:raise RuntimeError(f'第 {i} 行公式识别失败：{exc}') from exc
        results.append(dict(box=box,latex=latex))
    return results
