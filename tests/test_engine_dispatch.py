import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.service import protocol
from app.service.dispatch import Service,ServiceError


class DispatchTests(unittest.TestCase):
    def test_connection_baseline(self):
        first,second=Mock(),Mock()
        p={'slot':'editing','text':'A'}
        self.service.handle('draft.save',p,first)
        self.service.handle('draft.load',p,second)
        self.service.handle('draft.save',dict(p,text='B'),first)
        with self.assertRaises(ServiceError):self.service.handle('draft.clear',p,second)
        with self.assertRaises(ServiceError):self.service.handle('draft.save',p,Mock())
        self.assertEqual(self.service.handle('draft.load',p,first)['text'],'B')

    def test_capture_draft_conflict_preserves_delivery(self):
        from app.service.engine import EngineWindow
        from app.drafts import Draft
        path=self.data/'ocr_draft.tex'
        path.write_text('initial')
        w=Mock(capture_slot=Draft(path),capture_connection=Mock(),capture_document='doc')
        w._payload.return_value={}
        path.write_text('manual')
        EngineWindow._recognized(w,[{'latex':'new'}])
        payload=w._send_capture_event.call_args.args[2]
        self.assertIn('warning',payload)
        self.assertEqual(path.read_text(),'manual')

    def test_registration_rollback(self):
        old=self.service.settings.values['hotkey']
        self.service.apply_hotkey=Mock(return_value=(True,''))
        with patch.object(Path,'replace',side_effect=OSError('disk')):
            self.error('settings.set',{'values':{'hotkey':'Ctrl+Alt+F8'}})
        self.assertEqual(self.service.apply_hotkey.call_args.args,(old,False))

    def test_office_reset_and_zoom(self):
        for value in (74,401,True,'100'):
            self.assertEqual(self.error('settings.set',{'values':{'editor_zoom':value,'device':'cuda'}}).code,protocol.SETTINGS_FAILED)
        self.assertEqual(self.call('settings.get',{})['values']['device'],'cpu')
        for value in (75,400):
            self.call('settings.set',{'values':{'editor_zoom':value}})
        self.call('settings.set',{'values':{'office_xsl_dir':''}})
        self.assertEqual(self.error('settings.set',{'values':{'office_xsl_dir':str(self.data)}}).code,protocol.SETTINGS_FAILED)
        (self.data/'MML2OMML.XSL').touch()
        self.call('settings.set',{'values':{'office_xsl_dir':str(self.data)}})

    def test_engine_hotkey_prefers_the_desktop_editor(self):
        from app.service.engine import EngineWindow

        window = Mock(closing=False, hotkey_text='Ctrl+Alt+Z')
        with patch('app.hotkey.forward_capture_to_desktop', side_effect=[True, False]) as forward:
            EngineWindow._hotkey_capture(window)
            window.start_capture.assert_not_called()
            EngineWindow._hotkey_capture(window)
            window.start_capture.assert_called_once_with()
        self.assertEqual(forward.call_count, 2)

    def test_screenshot_result_is_sent_to_owner_without_broadcast(self):
        from app.service.engine import EngineWindow

        window = Mock()
        owner = Mock(closed=False)
        window.capture_connection = owner
        window.capture_document = 'C:/work/result.docx'
        window._payload.return_value = {'blocks': [{'latex': 'x=1'}]}
        window._send_capture_event.side_effect = EngineWindow._send_capture_event
        with patch('app.service.engine.user_data_dir', return_value=self.data):
            EngineWindow._recognized(window, [{'latex': 'x=1'}])
        owner.send.assert_called_once_with(protocol.notification('ocr.result', {
            'blocks': [{'latex': 'x=1'}], 'document': 'C:/work/result.docx',
        }))
        window._broadcast.assert_not_called()
        self.assertEqual((self.data/'ocr_draft.tex').read_text(encoding='utf-8'), 'x=1')

    def test_screenshot_passes_only_requesting_connection_and_document(self):
        connection = object()
        self.service.trigger_capture = Mock()
        response = self.service.handle('screenshot.capture', {'document': 'C:/work/result.docx'}, connection)
        self.assertTrue(response['started'])
        self.service.trigger_capture.assert_called_once_with(connection, 'C:/work/result.docx')
        with self.assertRaises(ServiceError):
            self.service.handle('screenshot.capture', {}, connection)
        self.service.trigger_capture.assert_called_once()

    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.data=Path(self.folder.name)
        self.service=Service(self.data)

    def call(self,method,params=None):
        return self.service.handle(method,params or {})

    def error(self,method,params=None):
        with self.assertRaises(ServiceError) as caught:
            self.call(method,params)
        return caught.exception

    def test_ping_and_hello(self):
        self.assertTrue(self.call('ping')['alive'])
        hello=self.call('hello',{'word':{'version':'15.0','bitness':'x86','locale':'zh-CN','extra':'ignored'}})
        self.assertEqual(hello['protocol'],protocol.PROTOCOL_VERSION)
        self.assertIn('ocr',hello['features'])
        self.assertIsInstance(hello['model_ready'],bool)
        self.assertEqual(hello['word'],{'version':'15.0','bitness':'x86','locale':'zh-CN'})
        self.assertEqual(hello['data_dir'],str(self.data))

    def test_unknown_method_and_params_shape(self):
        self.assertEqual(self.error('nope.method').code,protocol.UNKNOWN_METHOD)
        with self.assertRaises(ServiceError) as caught:
            self.service.handle('ping',[])
        self.assertEqual(caught.exception.code,protocol.BAD_REQUEST)

    def test_convert_to_mathml_returns_mathml_and_rtf(self):
        result=self.call('convert.to_mathml',{'formulas':['x^{2}+1']})
        self.assertEqual(result['font'],'Cambria Math')
        block=result['blocks'][0]
        self.assertEqual(block['latex'],'x^{2}+1')
        self.assertIn('math',block['mathml'])
        rtf=base64.b64decode(block['rtf_base64'])
        self.assertTrue(rtf.startswith(b'{\\rtf'))

    def test_convert_to_omml_and_back(self):
        omml=self.call('convert.to_omml',{'formulas':[r'\frac{1}{2}']})['blocks'][0]['omml']
        self.assertIn('oMath',omml)
        latex=self.call('convert.from_omml',{'omml':omml})['latex']
        self.assertIn('frac',latex)

    def test_invalid_formula_reports_convert_failed(self):
        error=self.error('convert.to_mathml',{'formulas':[r'\notarealcommand{']})
        self.assertEqual(error.code,protocol.CONVERT_FAILED)
        self.assertEqual(self.error('convert.to_mathml',{'formulas':[]}).code,protocol.BAD_REQUEST)

    def test_payload_for_text_matches_formula_blocks(self):
        payload=self.service.payload_for_text('x=1\n\ny=2')
        self.assertEqual([block['latex'] for block in payload['blocks']],['x=1','y=2'])

    def test_draft_slots_round_trip_and_clear(self):
        self.call('draft.save',{'slot':'editing','text':'x^2'})
        self.assertEqual((self.data/'draft.tex').read_text(encoding='utf-8'),'x^2')
        self.assertEqual(self.call('draft.load',{'slot':'editing'})['text'],'x^2')
        self.call('draft.clear',{'slot':'editing'})
        self.assertEqual(self.call('draft.load',{'slot':'editing'})['text'],'')
        self.assertEqual(self.error('draft.load',{'slot':'anything'}).code,protocol.BAD_REQUEST)

    def test_settings_get_and_valid_set(self):
        values=self.call('settings.get')['values']
        self.assertIn('font',values)
        updated=self.call('settings.set',{'values':{'device':'cuda','auto_multiline':False}})
        self.assertEqual(updated['values']['device'],'cuda')
        self.assertFalse(json.loads((self.data/'settings.json').read_text(encoding='utf-8'))['auto_multiline'])

    def test_settings_reject_invalid_values(self):
        self.assertEqual(self.error('settings.set',{'values':{'editor_zoom':10}}).code,protocol.SETTINGS_FAILED)
        self.assertEqual(self.error('settings.set',{'values':{'device':'gpu'}}).code,protocol.SETTINGS_FAILED)
        self.assertEqual(self.error('settings.set',{'values':{'unknown':1}}).code,protocol.SETTINGS_FAILED)
        self.assertEqual(self.error('settings.set',{'values':{'font':' '}}).code,protocol.SETTINGS_FAILED)

    def test_hotkey_change_requires_engine_callback(self):
        error=self.error('settings.set',{'values':{'hotkey':'Ctrl+Alt+F9'}})
        self.assertEqual(error.code,protocol.SETTINGS_FAILED)
        self.assertEqual(self.service.settings.values['hotkey'],'Ctrl+Alt+Z')

    def test_engine_shutdown_sets_flag(self):
        self.assertTrue(self.call('engine.shutdown')['shutdown'])
        self.assertTrue(self.service.shutdown_requested)

    def test_ocr_rejects_missing_image(self):
        error=self.error('ocr.recognize',{'image_path':str(self.data/'missing.png')})
        self.assertEqual(error.code,protocol.BAD_REQUEST)

    def test_ocr_returns_blocks_and_deletes_ipc_image(self):
        from unittest.mock import patch
        from PIL import Image
        ipc=self.data/'ipc';ipc.mkdir()
        image=ipc/'shot.png'
        Image.new('RGB',(40,20),'white').save(image)
        with patch('app.ocr.service.recognize_many',return_value=[{'latex':'x=1','box':(1,2,3,4)}]),patch('app.ocr.service.pop_notices',return_value=[]):
            result=self.call('ocr.recognize',{'image_path':str(image),'multi':True,'device':'cpu'})
        self.assertEqual(result['blocks'],[{'latex':'x=1','box':[1,2,3,4]}])
        self.assertFalse(image.exists())

    def test_ocr_model_missing_reports_code(self):
        from unittest.mock import patch
        from PIL import Image
        image=self.data/'shot.png'
        Image.new('RGB',(10,10),'white').save(image)
        with patch('app.service.dispatch.resolve_model_dir',side_effect=RuntimeError('missing')):
            error=self.error('ocr.recognize',{'image_path':str(image)})
        self.assertEqual(error.code,protocol.MODEL_MISSING)


if __name__=='__main__':
    unittest.main()
