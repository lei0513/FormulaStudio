import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings

class StandaloneTests(unittest.TestCase):
    def test_compact_window_keeps_toolbar_accessible(self):
        import test_visual_editor as vt
        from PySide6.QtCore import QCoreApplication,QEvent
        from app.ui.main import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            w=MainWindow(Path(folder));w.resize(900,760);w.show();vt._APP.processEvents()
            try:self.assertLessEqual(w.width(),950,'Toolbar forces the window beyond a compact desktop')
            finally:w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def test_settings_center_applies_defaults_and_recovers_them(self):
        import test_visual_editor as vt
        from PySide6.QtCore import QCoreApplication,QEvent
        from app.ui.main import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);w=MainWindow(root)
            try:
                c=w.settings_center
                self.assertEqual(w.device.currentText(),'cpu')
                c.device.setCurrentText('cuda');c.auto_multiline.setChecked(False);c.show_source.setChecked(False);c.restore_drafts.setChecked(False);c.zoom.setValue(150)
                w.editor.setPlainText('x=4');w.save_settings()
                self.assertEqual(w.device.currentText(),'cuda');self.assertFalse(w.multi.isChecked());self.assertFalse(w.source_group.isChecked())
                before=(root/'settings.json').read_bytes();c.office_dir.setText(str(root/'missing-office'))
                with self.assertRaises(ValueError):w.save_settings()
                self.assertEqual((root/'settings.json').read_bytes(),before)
            finally:w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            again=MainWindow(root)
            try:
                self.assertEqual(again.device.currentText(),'cuda')
                self.assertFalse(again.source_group.isChecked());self.assertEqual(again.editor.toPlainText(),'');self.assertEqual(again.settings_center.zoom.value(),150)
                vt.VisualEditorTests.wait_for(self,lambda:again.ocr_preview.editor.ready)
                size=[];again.ocr_preview.editor.page().runJavaScript('getComputedStyle(document.getElementById("formula")).fontSize',size.append)
                vt.VisualEditorTests.wait_for(self,lambda:bool(size))
                self.assertEqual(size[0],'24px')
            finally:again.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def test_source_release_contains_rebuild_configuration(self):
        from tools.build_release import release_files,ROOT
        paths={p.relative_to(ROOT).as_posix() for p in release_files()}
        self.assertIn('FormulaStudio.spec',paths)
        self.assertIn('installer/FormulaStudio.iss',paths)
    def test_frozen_paths_keep_user_data_outside_installation(self):
        import app.runtime as runtime
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with patch.object(runtime.sys,'frozen',True,create=True),patch.object(runtime.sys,'_MEIPASS',str(root/'app/_internal'),create=True),patch.object(runtime.sys,'executable',str(root/'app/FormulaStudio.exe')),patch.dict(runtime.os.environ,{'LOCALAPPDATA':str(root/'user'),'FORMULA_STUDIO_DATA_DIR':''}):
                self.assertEqual(runtime.resource_root(),root/'app/_internal')
                self.assertEqual(runtime.install_root(),root/'app')
                self.assertEqual(runtime.user_data_dir(),root/'user/FormulaStudio')
                self.assertEqual(runtime.default_model_dir(),root/'app/models')

    def test_unified_settings_preserve_bool_numeric_and_path_types(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json'
            s=Settings(path);s.values.update(auto_multiline=False,show_source=False,restore_drafts=False,editor_zoom=150,office_xsl_dir='C:/Office')
            s.save();loaded=Settings(path)
            self.assertEqual(loaded.values['editor_zoom'],150)
            self.assertIs(loaded.values['auto_multiline'],False)
            self.assertIs(loaded.values['show_source'],False)
            self.assertEqual(loaded.values['office_xsl_dir'],'C:/Office')

    def test_invalid_new_settings_fall_back_safely(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json';path.write_text(json.dumps({'editor_zoom':9999,'auto_multiline':'false'}))
            s=Settings(path)
            self.assertEqual(s.values['editor_zoom'],200)
            self.assertIs(s.values['auto_multiline'],True)
            self.assertTrue(s.warning)

    def test_resolve_model_dir_falls_back_to_default_when_setting_invalid(self):
        import app.runtime as runtime
        with tempfile.TemporaryDirectory() as missing:
            self.assertTrue(runtime.model_dir_ready(runtime.default_model_dir()))
            self.assertEqual(runtime.resolve_model_dir(missing),runtime.default_model_dir())
            self.assertEqual(runtime.resolve_model_dir(r'C:\no\such\dir\models'),runtime.default_model_dir())

    def test_resolve_model_dir_raises_clear_error_when_nothing_deployed(self):
        import app.runtime as runtime
        with tempfile.TemporaryDirectory() as missing:
            with patch.object(runtime,'default_model_dir',return_value=Path(missing)):
                with self.assertRaises(RuntimeError) as ctx:
                    runtime.resolve_model_dir(r'C:\no\such\dir\models')
                message=str(ctx.exception)
                self.assertIn('已检查',message)
                self.assertIn('pix2text',message)

    def test_main_window_self_heals_invalid_model_dir_setting(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        from app.ui.main import MainWindow
        import app.runtime as runtime
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            settings=root/'settings.json'
            settings.write_text(json.dumps({'model_dir':r'Z:\不存在\models'}),encoding='utf-8')
            w=MainWindow(root)
            try:
                self.assertEqual(Path(w.settings.values['model_dir']),runtime.default_model_dir())
                self.assertTrue(w._model_notice)
                saved=json.loads(settings.read_text(encoding='utf-8'))
                self.assertEqual(Path(saved['model_dir']),runtime.default_model_dir())
            finally:w.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
