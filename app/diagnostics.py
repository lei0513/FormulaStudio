"""Read-only compatibility inventory; no downloads or Office automation."""
import ctypes,importlib.util,os,platform,shutil,struct,subprocess,sys
from pathlib import Path
from app.runtime import resource_root,install_root,user_data_dir,default_model_dir
from app.ocr.service import cuda_ready
from app import __version__

CUDA_MIN_DRIVER=(527,41)
CUDA_RECOMMENDED_DRIVER=(570,0)
CUDA_MIN_COMPUTE=5.0
CUDA_MAX_COMPUTE=12.0
CUDA_MIN_VRAM_MB=1024
CUDA_DLLS=('cudart64_12.dll','cublas64_12.dll','cublasLt64_12.dll','cufft64_11.dll','cudnn64_9.dll')

def _nvidia_smi():
    candidates=[shutil.which('nvidia-smi'),Path(os.environ.get('WINDIR','C:/Windows'))/'System32'/'nvidia-smi.exe',Path('C:/Program Files/NVIDIA Corporation/NVSMI/nvidia-smi.exe')]
    for item in candidates:
        if item and Path(item).is_file():return str(item)
    return None

def _smi_query(executable,fields):
    try:result=subprocess.run([executable,f'--query-gpu={fields}','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=15)
    except (OSError,subprocess.SubprocessError):return None
    if result.returncode!=0:return None
    lines=[line.strip() for line in result.stdout.splitlines() if line.strip()]
    return lines[0] if lines else None

def _number(text):
    try:return float(text)
    except (TypeError,ValueError):return None

def _driver_tuple(version):
    try:return tuple(int(part) for part in version.split('.')[:2])
    except (AttributeError,ValueError):return None

def _dll_status():
    status={}
    for name in CUDA_DLLS:
        try:ctypes.CDLL(name);status[name]=True
        except OSError:status[name]=False
    return status

def gpu_environment():
    """Collect driver, architecture, VRAM and runtime conclusions without loading weights."""
    report={'nvidia_smi':_nvidia_smi(),'name':None,'driver_version':None,'compute_capability':None,'memory_total_mb':None,'memory_free_mb':None,
            'requirements':{'min_driver':'527.41','recommended_driver':'570 及以上','compute_capability':'5.0–12.0','min_vram_mb':CUDA_MIN_VRAM_MB},
            'cuda_provider':False,'dlls':{},'verdict':'cpu','reasons':[]}
    reasons=report['reasons']
    if not report['nvidia_smi']:
        reasons.append('未检测到 nvidia-smi：没有 NVIDIA 显卡或驱动未安装；AMD、Intel 显卡与核显只能用 CPU。')
        return report
    line=_smi_query(report['nvidia_smi'],'name,driver_version,compute_cap,memory.total,memory.free')
    fields=[part.strip() for part in line.split(',')] if line else []
    if len(fields)>=5:
        report['name']=fields[0] or None
        report['driver_version']=fields[1] if fields[1] and '[N/A]' not in fields[1] else None
        capability=_number(fields[2])
        report['compute_capability']=round(capability,1) if capability is not None else None
        total=_number(fields[3]);report['memory_total_mb']=int(total) if total is not None else None
        free=_number(fields[4]);report['memory_free_mb']=int(free) if free is not None else None
    else:
        reasons.append('nvidia-smi 未返回完整显卡信息，请更新 NVIDIA 驱动后重试。')
    driver=_driver_tuple(report['driver_version'])
    if driver is None:
        reasons.append('无法读取驱动版本；CUDA 12.x 要求 Windows 驱动不低于 527.41，建议 570 及以上。')
    elif driver<CUDA_MIN_DRIVER:
        reasons.append(f'驱动 {report["driver_version"]} 低于 CUDA 12.x 的最低要求 527.41，请升级到 570 及以上。')
    capability=report['compute_capability']
    if capability is None:
        reasons.append('驱动未报告计算能力；onnxruntime-gpu 的 CUDA 支持范围约为 5.0–12.0。')
    elif not CUDA_MIN_COMPUTE<=capability<=CUDA_MAX_COMPUTE:
        reasons.append(f'计算能力 {capability} 不在 onnxruntime-gpu 支持的 5.0–12.0 范围内（Kepler 及更早架构不支持）。')
    elif capability>=10 and driver is not None and driver<CUDA_RECOMMENDED_DRIVER:
        reasons.append(f'新架构显卡（计算能力 {capability}）需要 570 以上驱动，当前为 {report["driver_version"]}。')
    total=report['memory_total_mb']
    if total is not None and total<CUDA_MIN_VRAM_MB:
        reasons.append(f'显存 {total} MB 低于建议的 {CUDA_MIN_VRAM_MB} MB；实测 CUDA 会话约占 300 MB，但仍应留出余量。')
    ready,detail=cuda_ready()
    report['cuda_provider']=ready;report['cuda_detail']=detail
    report['dlls']=_dll_status()
    missing=[name for name,found in report['dlls'].items() if not found]
    if missing:
        reasons.append('CUDA 运行库未就绪，缺少：'+'、'.join(missing)+'（源码版重装 requirements-ocr.txt；独立版检查安装包完整性）。')
    if not ready:reasons.append(f'ONNX Runtime CUDA 执行器不可用：{detail}')
    report['verdict']='cuda' if not reasons else 'cpu'
    return report

def compatibility_report(model_dir=None):
    root=resource_root();models=Path(model_dir or default_model_dir())
    report={'version':__version__,'os':platform.platform(),'architecture_bits':struct.calcsize('P')*8,'frozen':bool(getattr(sys,'frozen',False)),'executable':sys.executable,'resource_root':str(root),'install_root':str(install_root()),'data_dir':str(user_data_dir()),'target':'Windows 10/11 x64; Word 2013+（其他版本需实际验证）'}
    report['resources']={name:(root/name).is_file() for name in ('assets/editor.html','assets/preview.html','assets/mathjax.js','assets/mathlive/mathlive.js','assets/mathlive/fonts/KaTeX_Main-Regular.woff2')}
    required={'pix2text':['config.json','encoder_model.onnx','decoder_model.onnx','preprocessor_config.json','tokenizer.json']}
    report['models']={model:{name:(models/model/name).is_file() for name in names} for model,names in required.items()}
    from app.converters.core import office_xsl
    try:report['office_xsl']=str(office_xsl('MML2OMML.XSL'))
    except RuntimeError:report['office_xsl']=None
    try:
        from app.math_fonts import validate_math_font
        report['cambria_math']=validate_math_font('Cambria Math')
    except (ValueError,OSError,ImportError):report['cambria_math']=None
    report['editor_ready']=all(report['resources'].values()) and report['architecture_bits']==64
    available,detail=cuda_ready()
    report['cuda']=dict(available=available,detail=detail)
    report['gpu']=gpu_environment()
    report['notes']=['编辑和本地识别不需要Office；Word结构化转换需Office转换文件。','CUDA为可选外部环境，离线安装包默认CPU。','清单存在仅证明组件可用，不等于其他Windows或Office版本已实测。']
    return report
