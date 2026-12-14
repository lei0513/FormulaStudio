"""Check deployment without loading OCR weights or downloading anything."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def installed(module):
    try:return importlib.util.find_spec(module) is not None
    except (ModuleNotFoundError,ValueError):return False

def check():
    report={'python':sys.version.split()[0],
            'base':{name:installed(name) for name in ('PySide6','docx','lxml','PIL','fontTools','latex2mathml')},
            'ocr':{name:installed(name) for name in ('transformers','onnxruntime','huggingface_hub')},
            'assets':{name:(ROOT/'assets'/name).is_file() for name in ('preview.html','mathjax.js','editor.html','mathlive/mathlive.js','mathlive/fonts/KaTeX_Main-Regular.woff2')}}
    required={'pix2text':['config.json','encoder_model.onnx','decoder_model.onnx','preprocessor_config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','generation_config.json']}
    report['models']={model:{name:(ROOT/'models'/model/name).is_file() for name in names} for model,names in required.items()}
    try:
        from app.converters.core import office_xsl
        report['office_xsl']=str(office_xsl('MML2OMML.XSL'))
    except (ImportError,RuntimeError) as exc:report['office_xsl']=str(exc)
    try:
        from app.math_fonts import validate_math_font
        report['default_math_font']=validate_math_font('Cambria Math')
    except (ImportError,ValueError,OSError) as exc:report['default_math_font']=str(exc)
    try:
        from app.ocr.service import cuda_ready
        ready,detail=cuda_ready()
        report['cuda']={'available':ready,'detail':detail}
    except (ImportError,OSError,RuntimeError) as exc:report['cuda']={'available':False,'detail':str(exc)}
    try:
        from app.diagnostics import gpu_environment
        report['gpu']=gpu_environment()
    except (ImportError,OSError,RuntimeError) as exc:report['gpu']={'verdict':'cpu','reasons':[str(exc)],'dlls':{}}
    report['core_ready']=sys.version_info[:2]==(3,12) and all(report['base'].values()) and all(report['assets'].values())
    return report

def describe_gpu(gpu):
    lines=[]
    if gpu.get('nvidia_smi'):
        lines.append(f"显卡: {gpu.get('name') or '未知'}；驱动 {gpu.get('driver_version') or '未知'}（需要 ≥527.41，建议 ≥570）；计算能力 {gpu.get('compute_capability') or '未知'}（需要 5.0–12.0）")
        total=gpu.get('memory_total_mb');free=gpu.get('memory_free_mb')
        if total is not None:lines.append(f"显存: 总量 {total} MB，当前可用 {free if free is not None else '未知'} MB（建议 ≥{gpu.get('requirements',{}).get('min_vram_mb',1024)} MB）")
        missing=[name for name,found in gpu.get('dlls',{}).items() if not found]
        lines.append('CUDA 运行库: '+'未就绪，缺少 '+', '.join(missing) if missing else 'CUDA 运行库: 可加载（cudart、cublas、cublasLt、cufft、cudnn）')
    else:
        lines.append('显卡: 未检测到 NVIDIA 显卡或 nvidia-smi；AMD、Intel 显卡与核显不支持 CUDA')
    lines.append('GPU 结论: ' + ('可以尝试 CUDA 识别' if gpu.get('verdict')=='cuda' else '仅使用 CPU'))
    for reason in gpu.get('reasons',[]):lines.append('  - '+reason)
    lines.append('回退说明: 不满足上述条件时识别自动使用 CPU，功能完整但速度较慢；也可在识别页或设置中心把设备改为 CPU。')
    return lines

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--json',action='store_true');args=parser.parse_args()
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    report=check()
    if args.json:print(json.dumps(report,ensure_ascii=False,indent=2))
    else:
        print('Python:',report['python'])
        for group in ('base','ocr','assets'):
            for name,found in report[group].items():print(group,name,'可用' if found else '缺失')
        for model,files in report['models'].items():print(model,'模型文件齐全' if all(files.values()) else '缺失：'+', '.join(name for name,found in files.items() if not found))
        print('Office XSLT:',report['office_xsl']);print('数学字体:',report['default_math_font'])
        print('CUDA:',report['cuda']['available'],report['cuda']['detail'])
        for line in describe_gpu(report['gpu']):print(line)
        print('基础编辑环境检查通过' if report['core_ready'] else '基础环境不完整，请安装 Python 3.12 和基础依赖并检查 assets')
    return 0 if report['core_ready'] else 1

if __name__=='__main__':sys.exit(main())
