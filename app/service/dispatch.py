"""Engine-side method dispatch.

Every method reuses the desktop modules; the Word add-in never re-implements
LaTeX, MathML, OMML, draft or settings logic.
"""
import base64
import logging
from pathlib import Path

from app import __version__
from app.clipboard import mathml_document
from app.converters.core import latex_to_omml,omml_to_latex
from app.drafts import Draft
from app.math_rtf import math_rtf
from app.ocr import service as ocr
from app.ocr.results import formula_blocks
from app.runtime import resolve_model_dir,user_data_dir
from app.service import protocol
from app.settings import Settings

SLOTS={'editing':'draft.tex','ocr':'ocr_draft.tex','previous':'previous-draft.tex'}
BOOL_KEYS={'auto_multiline','show_source','restore_drafts','hotkey_force','hotkey_checked'}
TEXT_KEYS={'font','model_dir','hotkey','office_xsl_dir'}
FEATURES=['ocr','mathml','omml','docx','drafts','settings','diagnostics']

class ServiceError(Exception):
    def __init__(self,code,message,detail=''):
        super().__init__(message)
        self.code=code
        self.message=message
        self.detail=detail

class Service:
    """One engine instance; methods are plain Python so tests need no pipe."""
    def __init__(self,data_dir=None,hotkey_status=None,apply_hotkey=None,trigger_capture=None):
        self.data_dir=Path(data_dir or user_data_dir())
        self.settings=Settings(self.data_dir/'settings.json')
        self.shutdown_requested=False
        self.hotkey_status=hotkey_status
        self.apply_hotkey=apply_hotkey
        self.trigger_capture=trigger_capture
        self.emit=None
        self._local_slots={}
        self._handlers={
            'hello':self._hello,
            'ping':self._ping,
            'ocr.recognize':self._ocr_recognize,
            'screenshot.capture':self._screenshot_capture,
            'convert.to_mathml':self._convert_to_mathml,
            'convert.to_omml':self._convert_to_omml,
            'convert.from_omml':self._convert_from_omml,
            'export.docx':self._export_docx,
            'draft.load':self._draft_load,
            'draft.save':self._draft_save,
            'draft.clear':self._draft_clear,
            'settings.get':self._settings_get,
            'settings.set':self._settings_set,
            'diagnostics.get':self._diagnostics_get,
            'hotkey.status':self._hotkey_status,
            'cancel':self._cancel,
            'engine.shutdown':self._engine_shutdown,
        }

    def handle(self,method,params,connection=None):
        handler=self._handlers.get(method)
        if handler is None:
            raise ServiceError(protocol.UNKNOWN_METHOD,'未知方法：'+str(method))
        if params is None:params={}
        if not isinstance(params,dict):
            raise ServiceError(protocol.BAD_REQUEST,'params 必须是 JSON 对象')
        if method in ('draft.load','draft.save','draft.clear'):
            slots=self._local_slots if connection is None else vars(connection).setdefault('_draft_slots',{})
            return handler(params,slots)
        if method == 'screenshot.capture':
            return handler(params, connection)
        return handler(params)

    def _notify(self,event,data=None):
        if self.emit is None:return
        try:self.emit(protocol.notification(event,data))
        except Exception:logging.exception('发送管道通知失败：%s',event)

    def _text(self,params,key,required=True):
        value=params.get(key)
        if value is None:
            if required:raise ServiceError(protocol.BAD_REQUEST,'缺少参数：'+key)
            return ''
        if not isinstance(value,str):raise ServiceError(protocol.BAD_REQUEST,'参数 '+key+' 必须是字符串')
        if required and not value.strip():raise ServiceError(protocol.BAD_REQUEST,'参数 '+key+' 不能为空')
        return value

    def _formulas(self,params):
        formulas=params.get('formulas')
        if not isinstance(formulas,list) or not formulas:
            raise ServiceError(protocol.BAD_REQUEST,'formulas 必须是非空数组')
        for formula in formulas:
            if not isinstance(formula,str) or not formula.strip():
                raise ServiceError(protocol.BAD_REQUEST,'formulas 中每个公式都必须是非空字符串')
        return formulas

    def _font(self,params):
        font=params.get('font') or self.settings.values['font']
        if not isinstance(font,str) or not font.strip():
            raise ServiceError(protocol.BAD_REQUEST,'font 必须是非空字符串')
        return font.strip()

    def _model_dir(self):
        try:return resolve_model_dir(self.settings.values['model_dir'])
        except RuntimeError:return None

    def _hello(self,params):
        resolved=self._model_dir()
        word=params.get('word') if isinstance(params.get('word'),dict) else {}
        return {
            'engine_version':__version__,
            'protocol':protocol.PROTOCOL_VERSION,
            'features':FEATURES,
            'model_ready':resolved is not None,
            'model_dir':str(resolved) if resolved is not None else None,
            'device':self.settings.values['device'],
            'data_dir':str(self.data_dir),
            'word':{key:word[key] for key in ('version','bitness','locale') if isinstance(word.get(key),str)},
        }

    def _ping(self,params):
        return {'alive':True,'engine_version':__version__}

    def _ocr_recognize(self,params):
        path=Path(self._text(params,'image_path'))
        if not path.is_file():
            raise ServiceError(protocol.BAD_REQUEST,'图片不存在：'+str(path))
        multi=bool(params.get('multi',True))
        device=params.get('device') or self.settings.values['device']
        if device not in ('cpu','cuda'):
            raise ServiceError(protocol.BAD_REQUEST,'device 必须是 cpu 或 cuda')
        model_dir=self._model_dir()
        if model_dir is None:
            raise ServiceError(protocol.MODEL_MISSING,'本地识别模型未部署，请在设置中指定模型目录')
        from PIL import Image
        try:
            with Image.open(path) as image:image=image.copy()
        except Exception as exc:
            raise ServiceError(protocol.OCR_FAILED,'无法读取图片：'+str(exc)) from exc
        self._notify('ocr.progress',{'stage':'model_load','device':device})
        ocr.clear_notices()
        try:
            if multi:
                blocks=[{'latex':item['latex'],'box':list(item['box'])} for item in ocr.recognize_many(image,device,str(model_dir))]
            else:
                blocks=[{'latex':ocr.recognize(image,device,str(model_dir)),'box':None}]
        except RuntimeError as exc:
            raise ServiceError(protocol.OCR_FAILED,str(exc)) from exc
        except ValueError as exc:
            raise ServiceError(protocol.BAD_REQUEST,str(exc)) from exc
        finally:
            self._discard_image(path)
        notices=ocr.pop_notices()
        for block in blocks:
            self._notify('ocr.progress',{'stage':'inspected','latex':block['latex']})
        return {'blocks':blocks,'notices':notices,'device':device,'multi':multi}

    def _discard_image(self,path):
        ipc=(self.data_dir/'ipc').resolve()
        try:
            if path.resolve().parent==ipc:path.unlink(missing_ok=True)
        except OSError:
            logging.warning('临时图片清理失败：%s',path)

    def payload_for_text(self,text,font=None):
        """Build the per-formula payload shared by OCR notifications and add-in inserts."""
        blocks=formula_blocks(text)
        return self.payload_for_formulas(blocks,font)

    def payload_for_formulas(self,formulas,font=None):
        font=font or self.settings.values['font']
        payload=[]
        for latex in formulas:
            try:
                mathml=mathml_document([latex],font)
                rtf=math_rtf([latex],font)
            except ValueError as exc:
                raise ServiceError(protocol.CONVERT_FAILED,'公式转换失败：'+str(exc),latex) from exc
            payload.append({'latex':latex,'mathml':mathml,'rtf_base64':base64.b64encode(rtf).decode('ascii')})
        return {'blocks':payload,'font':font}

    def _convert_to_mathml(self,params):
        return self.payload_for_formulas(self._formulas(params),self._font(params))

    def _convert_to_omml(self,params):
        formulas=self._formulas(params);font=self._font(params)
        from app.word_export import font_omml
        blocks=[]
        for latex in formulas:
            try:blocks.append({'latex':latex,'omml':font_omml(latex,font)})
            except ValueError as exc:
                raise ServiceError(protocol.CONVERT_FAILED,'公式转换失败：'+str(exc),latex) from exc
        return {'blocks':blocks,'font':font}

    def _convert_from_omml(self,params):
        omml=self._text(params,'omml')
        try:return {'latex':omml_to_latex(omml)}
        except ValueError as exc:
            raise ServiceError(protocol.CONVERT_FAILED,str(exc),omml) from exc

    def _export_docx(self,params):
        formulas=self._formulas(params);font=self._font(params)
        target=Path(self._text(params,'path'))
        if not target.is_absolute():
            raise ServiceError(protocol.BAD_REQUEST,'path 必须是绝对路径')
        if not target.parent.is_dir():
            raise ServiceError(protocol.BAD_REQUEST,'目标目录不存在：'+str(target.parent))
        from app.word_export import export_docx
        try:export_docx(formulas,target,font)
        except (ValueError,OSError) as exc:
            raise ServiceError(protocol.EXPORT_FAILED,'导出 DOCX 失败：'+str(exc)) from exc
        return {'path':str(target),'count':len(formulas)}

    def _slot(self,params):
        slot=self._text(params,'slot')
        if slot not in SLOTS:raise ServiceError(protocol.BAD_REQUEST,'未知草稿槽位：'+slot)
        return self.data_dir/SLOTS[slot]

    def _draft_load(self,params,slots):
        path=self._slot(params)
        slot=slots[path]=Draft(path)
        if slot.error:raise ServiceError(protocol.DRAFT_FAILED,str(slot.error))
        return {'slot':params['slot'],'text':slot.text}

    def _draft_save(self,params,slots):
        text=params.get('text')
        if not isinstance(text,str):raise ServiceError(protocol.BAD_REQUEST,'text 必须是字符串')
        path=self._slot(params)
        if path not in slots:slots[path]=Draft(path,False)
        try:slots[path].commit(text,force=True)
        except OSError as exc:raise ServiceError(protocol.DRAFT_FAILED,'草稿保存失败：'+str(exc)) from exc
        return {'slot':params['slot'],'saved':True}

    def _draft_clear(self,params,slots):
        self._draft_save(dict(params,text=''),slots)
        return {'slot':params['slot'],'cleared':True}

    def _settings_get(self,params):
        return {'values':dict(self.settings.values),'warning':self.settings.warning}

    def _settings_set(self,params):
        values=params.get('values')
        if not isinstance(values,dict) or not values:
            raise ServiceError(protocol.SETTINGS_FAILED,'values 必须是非空对象')
        validated=self._validate_settings(values)
        from app.settings import commit_settings
        try:commit_settings(self.settings,validated,self.apply_hotkey)
        except OSError as exc:raise ServiceError(protocol.SETTINGS_FAILED,str(exc)) from exc
        return {'values':dict(self.settings.values),'warning':self.settings.warning}

    def _validate_settings(self,values):
        from app.settings import validate_fields
        try:values=validate_fields(values)
        except ValueError as exc:raise ServiceError(protocol.SETTINGS_FAILED,str(exc)) from exc
        known=self.settings.values
        unknown=[key for key in values if key not in known]
        if unknown:raise ServiceError(protocol.SETTINGS_FAILED,'未知设置项：'+', '.join(unknown))
        for key,value in values.items():
            if key in BOOL_KEYS:
                if type(value) is not bool:raise ServiceError(protocol.SETTINGS_FAILED,'设置项 '+key+' 必须是布尔值')
            elif key in ('editor_zoom','office_xsl_dir'):continue
            elif key=='device':
                if value not in ('cpu','cuda'):raise ServiceError(protocol.SETTINGS_FAILED,'device 必须是 cpu 或 cuda')
            elif key in TEXT_KEYS:
                if not isinstance(value,str) or not value.strip():raise ServiceError(protocol.SETTINGS_FAILED,'设置项 '+key+' 必须是非空字符串')
            else:
                raise ServiceError(protocol.SETTINGS_FAILED,'设置项 '+key+' 不支持由引擎修改')
        return {key:(value.strip() if key in TEXT_KEYS else value) for key,value in values.items()}

    def _diagnostics_get(self,params):
        from app.diagnostics import compatibility_report
        model_dir=params.get('model_dir')
        if model_dir is not None and not isinstance(model_dir,str):
            raise ServiceError(protocol.BAD_REQUEST,'model_dir 必须是字符串')
        return compatibility_report(model_dir or self.settings.values['model_dir'])

    def _hotkey_status(self,params):
        if self.hotkey_status is None:
            return {'registered':False,'text':self.settings.values['hotkey'],'detail':'引擎未启用全局热键'}
        return self.hotkey_status()

    def _screenshot_capture(self,params,connection):
        if self.trigger_capture is None or connection is None:
            raise ServiceError(protocol.BAD_REQUEST,'截图识别不可用：引擎未启用截图')
        document = self._text(params, 'document')
        self.trigger_capture(connection, document)
        return {'started':True}

    def _cancel(self,params):
        return {'canceled':False,'reason':'ONNX 推理不可中断，结果将被丢弃'}

    def _engine_shutdown(self,params):
        self.shutdown_requested=True
        return {'shutdown':True}
