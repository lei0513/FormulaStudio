# Build with: python -m PyInstaller --noconfirm --clean FormulaStudio.spec
from pathlib import Path
import importlib
import sysconfig
import importlib.metadata as metadata
from PyInstaller.utils.hooks import collect_data_files,collect_dynamic_libs,collect_submodules,copy_metadata
root=Path(SPECPATH)
datas=[(str(root/'assets'),'assets')]
binaries=[]
hidden=['transformers.models.deit','transformers.models.vision_encoder_decoder','transformers.processing_utils','win32com.client','pythoncom','pywintypes','win32api','win32event','win32file','win32pipe','win32security','app.capture','app.service.engine','app.service.pipe','app.service.dispatch','app.service.protocol']
for package in ('transformers','tokenizers','latex2mathml'):
    datas+=collect_data_files(package)
# The CUDA 12.8 runtime ships as nvidia wheels; keep their site-packages layout so
# onnxruntime.preload_dlls(directory='') finds it in the frozen app as well.
for bin_directory in (Path(sysconfig.get_paths()['purelib'])/'nvidia').glob('*/bin'):
    for library in bin_directory.glob('*.dll'):
        binaries.append((str(library),'nvidia/'+bin_directory.parent.name+'/bin'))
binaries+=collect_dynamic_libs('onnxruntime')
for package in ('transformers','onnxruntime','tokenizers','huggingface-hub','safetensors','nvidia-cublas-cu12','nvidia-cudnn-cu12','nvidia-cufft-cu12','nvidia-cuda-runtime-cu12','nvidia-nvjitlink-cu12'):
    try:datas+=copy_metadata(package)
    except Exception:pass
hidden+=collect_submodules('transformers.models.trocr')
# transformers resolves the tokenizer class recorded in tokenizer_config.json by importing
# candidate model packages in mapping order (tokenization_auto.tokenizer_class_from_name).
# Pix2Text declares XLMRobertaTokenizerFast, so those candidates must be bundled or the
# frozen app raises "No module named 'transformers.models.<name>'" at recognition time.
for model_package in ('kosmos2','metaclip_2','xlm_roberta','xlm_roberta_xl','xmod'):
    try:
        importlib.import_module('transformers.models.'+model_package)
    except ImportError:
        continue
    hidden+=collect_submodules('transformers.models.'+model_package)
for distribution in metadata.distributions():
    try:datas+=copy_metadata(distribution.metadata['Name'])
    except Exception:pass
a=Analysis([str(root/'main.py')],pathex=[str(root)],binaries=binaries,datas=datas,hiddenimports=hidden,hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['PyQt5','PyQt6','PySide2','tensorflow','jax','notebook','IPython','pytest','tkinter'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='FormulaStudio',debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False,disable_windowed_traceback=False,version=str(root/'installer/version_info.txt'),icon=str(root/'assets/FormulaStudio.ico') if (root/'assets/FormulaStudio.ico').exists() else None)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='FormulaStudio')
