import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.hotkey import DEFAULT,label,normalize,parse

class HotkeyParsingTests(unittest.TestCase):
    def test_default_sequence_is_ctrl_alt_z(self):
        self.assertEqual(DEFAULT,'Ctrl+Alt+Z')
        modifiers,key=parse(DEFAULT)
        self.assertEqual(key,ord('Z'))
        self.assertTrue(modifiers)
    def test_sequences_are_normalized_to_one_canonical_form(self):
        for source in ('Ctrl+Alt+Z','ctrl+alt+z','Alt+Ctrl+Z',' control + alt + z '):
            with self.subTest(source=source):self.assertEqual(normalize(source),'Ctrl+Alt+Z')
        self.assertEqual(normalize('Meta+Shift+F5'),'Shift+Win+F5')
        self.assertEqual(normalize('Ctrl+1'),'Ctrl+1')
        self.assertEqual(label('shift+ctrl+alt+win+f12'),'Ctrl+Alt+Shift+Win+F12')
    def test_invalid_sequences_report_the_reason(self):
        for source in ('','Ctrl','Z','Ctrl+Alt+Z+X','Ctrl+Alt+?','Ctrl+Alt+F25','Ctrl++Z'):
            with self.subTest(source=source):
                with self.assertRaises(ValueError) as ctx:normalize(source)
                self.assertTrue(str(ctx.exception))

class HotkeySettingsTests(unittest.TestCase):
    def test_settings_default_and_persistence(self):
        from app.settings import Settings
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json';settings=Settings(path)
            self.assertEqual(settings.values['hotkey'],'Ctrl+Alt+Z')
            self.assertIs(settings.values['hotkey_force'],False)
            self.assertIs(settings.values['hotkey_checked'],False)
            settings.values.update(hotkey=normalize('alt+shift+x'),hotkey_force=True,hotkey_checked=True)
            settings.save()
            loaded=Settings(path)
            self.assertEqual(loaded.values['hotkey'],'Alt+Shift+X')
            self.assertIs(loaded.values['hotkey_force'],True)
            self.assertIs(loaded.values['hotkey_checked'],True)
    def test_invalid_saved_hotkey_falls_back_to_default(self):
        from app.settings import Settings
        for source in ({'hotkey':'Z'},{'hotkey':''},{'hotkey':5},{'hotkey_force':'yes'}):
            with self.subTest(source=source),tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'settings.json';path.write_text(json.dumps(source),encoding='utf-8')
                settings=Settings(path)
                self.assertEqual(settings.values['hotkey'],'Ctrl+Alt+Z')
                self.assertIs(settings.values['hotkey_force'],False)
                self.assertTrue(settings.warning)

class HotkeyWindowTests(unittest.TestCase):
    def window(self,folder):
        from PySide6.QtWidgets import QApplication
        from app.ui.main import MainWindow
        QApplication.instance() or QApplication([])
        return MainWindow(Path(folder))
    def close(self,window):
        from PySide6.QtCore import QCoreApplication,QEvent
        window.close();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
    def test_capture_button_shows_the_configured_shortcut(self):
        with tempfile.TemporaryDirectory() as folder:
            window=self.window(folder)
            try:
                self.assertEqual(window.hotkey_text,'Ctrl+Alt+Z')
                self.assertIn('Ctrl+Alt+Z',window.capture_button.text())
                self.assertIn('Ctrl+Alt+Z',window.capture_button.toolTip())
            finally:self.close(window)
    def test_capture_hides_then_restores_the_window(self):
        with tempfile.TemporaryDirectory() as folder:
            window=self.window(folder)
            try:
                with patch.object(window,'show_capture') as show_capture:
                    window.show();window.start_capture()
                    self.assertFalse(window.isVisible())
                    self.assertTrue(window.capture_pending)
                    show_capture.assert_not_called()
                    window.capture_closed()
                self.assertTrue(window.isVisible())
                self.assertFalse(window.capture_pending)
            finally:self.close(window)

    def test_native_and_forwarded_shortcuts_hide_the_desktop(self):
        import ctypes
        from ctypes.wintypes import MSG
        from PySide6.QtCore import QCoreApplication
        from app.hotkey import WM_HOTKEY
        with tempfile.TemporaryDirectory() as folder:
            window = self.window(folder)
            try:
                window.capture_message = 0xC001
                modifiers, key = parse(window.hotkey_text)
                for forwarded in (False, True):
                    with self.subTest(forwarded=forwarded), patch.object(window, 'show_capture'):
                        window.show()
                        window.hotkey = not forwarded
                        message = MSG()
                        if forwarded:
                            message.message = window.capture_message
                            message.wParam, message.lParam = modifiers, key
                        else:
                            message.message = WM_HOTKEY
                            message.wParam = window.hotkey_id
                        self.assertEqual(window.nativeEvent(b'windows_generic_MSG', ctypes.addressof(message)),
                                         (True, 0))
                        QCoreApplication.processEvents()
                        self.assertFalse(window.isVisible())
                        self.assertTrue(window.capture_pending)
                        window.capture_closed()
            finally:self.close(window)

    def test_running_word_engine_owns_the_shortcut_without_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self.window(folder)
            try:
                with patch('app.hotkey.register', return_value=(False, '占用')), patch(
                        'app.hotkey.engine_owns_shortcut', return_value=True), patch('app.hotkey.ForcedHotkey') as hook:
                    ok, _ = window.apply_hotkey(window.hotkey_text, force=True)
                self.assertTrue(ok)
                self.assertTrue(window.hotkey_retry.isActive())
                hook.assert_not_called()
            finally:self.close(window)
    def test_capture_result_is_recognized_without_using_the_button(self):
        from PySide6.QtCore import QCoreApplication
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            window=self.window(folder)
            try:
                calls=[]
                with patch.object(window,'run_ocr',side_effect=lambda:calls.append('ocr')):
                    window.capture_result(Image.new('RGB',(60,30),'white'))
                    self.assertIsNotNone(window.image)
                    self.assertTrue(window.capture_image)
                    window.capture_closed()
                    QCoreApplication.processEvents()
                self.assertEqual(calls,['ocr'])
                self.assertIn('自动识别',window.ocr_info.text())
            finally:self.close(window)
    def test_cancelled_capture_does_not_run_recognition(self):
        from PySide6.QtCore import QCoreApplication
        with tempfile.TemporaryDirectory() as folder:
            window=self.window(folder)
            try:
                with patch.object(window,'run_ocr') as run_ocr:
                    window.capture_closed()
                    QCoreApplication.processEvents()
                run_ocr.assert_not_called()
            finally:self.close(window)
    def test_saving_an_unsupported_shortcut_is_rejected(self):
        from PySide6.QtGui import QKeySequence
        with tempfile.TemporaryDirectory() as folder:
            window=self.window(folder)
            try:
                window.settings_center.hotkey.setKeySequence(QKeySequence('Z'))
                with self.assertRaises(ValueError) as ctx:window.save_settings()
                self.assertIn('快捷键',str(ctx.exception))
                self.assertEqual(window.settings.values['hotkey'],'Ctrl+Alt+Z')
            finally:self.close(window)

if __name__=='__main__':unittest.main()
