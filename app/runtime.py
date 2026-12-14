"""Paths shared by source runs and the self-contained Windows application."""
import os,sys
from pathlib import Path

def resource_root():
    return Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]

def install_root():
    return Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else resource_root()

def user_data_dir():
    custom=os.environ.get('FORMULA_STUDIO_DATA_DIR')
    if custom:return Path(custom).expanduser().resolve()
    if not getattr(sys,'frozen',False):return resource_root()/'data'
    return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'FormulaStudio'

def default_model_dir():return install_root()/'models'

MODEL='pix2text'
_MODEL_FILES=('config.json','encoder_model.onnx','decoder_model.onnx')

def model_dir_ready(folder):
    folder=Path(folder)
    return all((folder/MODEL/name).is_file() for name in _MODEL_FILES)

def resolve_model_dir(configured=None):
    """Pick the first folder that really contains the model.

    A stale or invalid saved model_dir must not break recognition when the
    bundled default model is present. Used by the UI before calling recognize();
    recognize() itself stays strict so callers can assert on missing models.
    """
    candidates=[]
    if configured:
        path=Path(configured).expanduser()
        if not path.is_absolute():path=install_root()/path
        candidates.append(path.resolve())
    candidates.append(default_model_dir())
    seen=set();ordered=[]
    for candidate in candidates:
        text=str(candidate)
        if text not in seen:seen.add(text);ordered.append(candidate)
    for candidate in ordered:
        if model_dir_ready(candidate):return candidate
    tried='；'.join(str(candidate/MODEL) for candidate in ordered)
    raise RuntimeError(f'{MODEL} 本地模型未部署。已检查：{tried}。请运行“下载识别模型.bat”下载模型，或在“系统设置”中指定包含 pix2text 模型的目录。')

def manual_path():
    installed=install_root()/'使用说明书.html'
    return installed if installed.is_file() else resource_root()/'assets/help/index.html'
