import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings
from app.ocr import service
from app.ocr.service import segment_image, recognize,normalize_image
from PIL import Image, ImageDraw

class ServiceTests(unittest.TestCase):
    def test_cuda_session_fallback_is_reused_until_unload(self):
        self.addCleanup(service.unload)
        self.addCleanup(service.clear_notices)
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)/service.MODEL
            model.mkdir()
            (model/'config.json').write_text('{}', encoding='utf-8')
            with patch.object(service, 'resolve_device', return_value='cuda'), patch.object(
                    service, '_load', return_value=(None, None, None, {}, 'cpu')) as load:
                self.assertEqual([service.prepare('cuda', directory) for _ in range(3)], ['cpu'] * 3)
                load.assert_called_once()
                self.assertTrue(any('自动改用 CPU' in notice for notice in service.pop_notices()))
                service.unload()
                self.assertEqual(service.prepare('cuda', directory), 'cpu')
                self.assertEqual(load.call_count, 2)

    def test_settings_persist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'s.json'; s=Settings(p); s.values['device']='cpu'; s.save()
            self.assertEqual(Settings(p).values['device'],'cpu')
    def test_invalid_settings_fall_back_without_losing_original(self):
        for source in ('{broken', '[]', '{"device":null,"model":"unknown","font":12,"model_dir":""}'):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as d:
                p=Path(d)/'settings.json';p.write_text(source,encoding='utf-8')
                settings=Settings(p)
                self.assertEqual(settings.values['font'],'Cambria Math')
                self.assertEqual(settings.values['device'],'cpu')
                self.assertTrue(settings.warning)
                self.assertEqual(p.read_text(encoding='utf-8'),source)
                settings.save()
                self.assertEqual(p.with_suffix('.invalid.json').read_text(encoding='utf-8'),source)
    def test_multiple_lines(self):
        img=Image.new('RGB',(300,150),'white'); draw=ImageDraw.Draw(img)
        draw.rectangle((10,10,100,25),fill='black'); draw.rectangle((10,90,100,105),fill='black')
        boxes=segment_image(img)
        self.assertEqual(len(boxes),2)
        self.assertLess(boxes[0][1],boxes[1][1])
    def test_transparent_and_rotated_images_normalized_before_split(self):
        image=Image.new('RGBA',(100,100),(0,0,0,0));draw=ImageDraw.Draw(image)
        draw.rectangle((10,10,60,20),fill='black');draw.rectangle((10,70,60,80),fill='black')
        self.assertEqual(normalize_image(image).getpixel((0,0)),(255,255,255))
        self.assertEqual(len(segment_image(image)),2)
        rotated=image.rotate(90,expand=True);rotated.getexif()[274]=6
        self.assertEqual(len(segment_image(rotated)),2)
    def test_missing_model(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError): recognize(Image.new('RGB',(20,20)),'cpu',Path(d))
    def test_cpu_device_does_not_probe_cuda(self):
        with patch.object(service,'cuda_ready',side_effect=AssertionError('CPU 不应探测 CUDA')):
            self.assertEqual(service.resolve_device('cpu'),'cpu')
    def test_cuda_device_falls_back_once_with_notice(self):
        service.clear_notices()
        with patch.object(service,'cuda_ready',return_value=(False,'当前 ONNX Runtime 未提供 CUDAExecutionProvider（1.32.0）')):
            self.assertEqual(service.resolve_device('cuda'),'cpu')
            self.assertEqual(service.resolve_device('cuda'),'cpu')
        notices=service.pop_notices()
        self.assertEqual(len(notices),1)
        self.assertIn('已自动改用 CPU',notices[0])
        self.assertIn('onnxruntime-gpu',notices[0])
    def test_gpu_check_reports_cpu_fallback_without_nvidia(self):
        from app import diagnostics
        with patch.object(diagnostics,'_nvidia_smi',return_value=None):
            report=diagnostics.gpu_environment()
        self.assertEqual(report['verdict'],'cpu')
        self.assertIn('NVIDIA',report['reasons'][0])
    def test_gpu_check_flags_unsupported_driver_and_architecture(self):
        from app import diagnostics
        with patch.object(diagnostics,'_nvidia_smi',return_value='nvidia-smi.exe'),patch.object(diagnostics,'_smi_query',return_value='NVIDIA GeForce GT 710, 472.12, 3.5, 2048, 1900'),patch.object(diagnostics,'cuda_ready',return_value=(True,'ONNX Runtime 1.23.2')):
            report=diagnostics.gpu_environment()
        joined=' '.join(report['reasons'])
        self.assertEqual(report['verdict'],'cpu')
        self.assertIn('472.12',joined)
        self.assertIn('3.5',joined)
    def test_cuda_ready_follows_onnx_providers(self):
        with patch('onnxruntime.get_available_providers',return_value=['CPUExecutionProvider']):
            self.assertFalse(service.cuda_ready()[0])
        with patch('onnxruntime.get_available_providers',return_value=['CUDAExecutionProvider','CPUExecutionProvider']),patch.object(service,'_cuda_dlls_ready',return_value=(True,None)):
            self.assertTrue(service.cuda_ready()[0])
        with patch('onnxruntime.get_available_providers',return_value=['CUDAExecutionProvider','CPUExecutionProvider']),patch.object(service,'_cuda_dlls_ready',return_value=(False,'cudnn64_9.dll')):
            ready,detail=service.cuda_ready()
            self.assertFalse(ready)
            self.assertIn('cudnn64_9.dll',detail)
    def test_onnx_cuda_session_failure_retries_on_cpu(self):
        class Session:
            def __init__(self,path,providers):self.path=path;self.providers=providers
        def open_session(path,providers):
            if 'CUDAExecutionProvider' in providers:raise RuntimeError('CUDAExecutionProvider is not available')
            return Session(path,providers)
        service.clear_notices()
        with patch('onnxruntime.InferenceSession',side_effect=open_session):
            (encoder,decoder),device=service._onnx_sessions(Path('models/pix2text'),'cuda')
        self.assertEqual(device,'cpu')
        self.assertEqual(decoder.providers,['CPUExecutionProvider'])
        self.assertIn('已自动改用 CPU',service.pop_notices()[0])
