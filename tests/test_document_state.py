import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app.document_state import Document


class StateTests(unittest.TestCase):
    def test_receipt(self):
        doc = Document()
        doc.change("A")
        submitted = doc.snapshot()
        doc.change("B")
        doc.saved(submitted)
        self.assertTrue(doc.modified)
        self.assertEqual(doc.text, "B")
        doc.change("A")
        self.assertFalse(doc.modified)
        self.assertNotEqual(doc.snapshot(), submitted)


class WindowTests(unittest.TestCase):
    def setUp(self):
        import test_visual_editor as qt
        from app.ui.main import MainWindow

        self.qt = qt
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = MainWindow(Path(tmp.name))
        self.addCleanup(self.w.close)

    def test_insert_is_independent(self):
        from app.ui.main import MainWindow

        root = self.w.data_dir
        self.w.editor.setPlainText("desktop")
        for name in ("draft.tex", "ocr_draft.tex", "previous-draft.tex"):
            (root / name).write_text("keep")
        insert = MainWindow(root, insert_mode=True, insert_result=root / "result.tex")
        insert.settings.values["insert_close_confirm"] = False
        insert.editor.setPlainText("x")
        insert.new_formula()
        insert.editor.setPlainText("y")
        self.assertTrue(insert.close())
        self.assertEqual((root / "result.tex").read_text(), "y")
        self.assertEqual(self.w.editor.toPlainText(), "desktop")
        for name in ("draft.tex", "ocr_draft.tex", "previous-draft.tex"):
            self.assertEqual((root / name).read_text(), "keep")
        self.w.editor.clear()

    def test_webengine_transfer(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.w
        wait = self.qt.VisualEditorTests().wait_for
        w.show()
        wait(lambda: w.visual.ready)
        w.editor.setPlainText("x")
        w.sync_source()
        w.ocr_result.setPlainText("y")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.use_ocr()
        for action, value in [(None, "y"), (w.undo_formula, "x"), (w.redo_formula, "y")]:
            if action:
                action()
            w.sync_source()
            result = []
            w.visual.snapshot(result.append)
            wait(lambda: bool(result))
            self.assertEqual(result[-1], value)

    def test_second_slot_retry(self):
        w = self.w
        w.editor.setPlainText("x")
        w.ocr_result.setPlainText("y")
        w.ocr_slot.path.mkdir()
        with patch.object(w, "error"):
            self.assertFalse(w.close())
        w.edit_slot.path.write_text("external")
        w.ocr_slot.path.rmdir()
        self.assertTrue(w.close())
        self.assertEqual(w.edit_slot.path.read_text(), "external")
        self.assertEqual(w.ocr_slot.path.read_text(), "y")

    def test_shortcut_replays_transfer(self):
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt

        w = self.w
        w.editor.setPlainText("A")
        w.ocr_result.setPlainText("B")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.use_ocr()
        QTest.keyClick(w.editor, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(w.editor.toPlainText(), "A")
        QTest.keyClick(w.editor, Qt.Key_Y, Qt.ControlModifier)
        self.assertEqual(w.editor.toPlainText(), "B")

    def test_transfer(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.w
        w.editor.setPlainText("A")
        w.ocr_result.setPlainText(" ")
        w.use_ocr()
        self.assertEqual(w.editor.toPlainText(), "A")
        w.ocr_result.setPlainText("B")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            w.use_ocr()
        self.assertEqual(w.editor.toPlainText(), "A")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.use_ocr()
        self.assertEqual(w.editor.toPlainText(), "B")
        w.undo_formula()
        self.assertEqual(w.editor.toPlainText(), "A")
        w.redo_formula()
        self.assertEqual(w.editor.toPlainText(), "B")

    def test_stale_clipboard(self):
        w = self.w
        w.source_timer.stop()
        w.sync_source()
        w.visual.ready = True
        pending = []
        with patch.object(w.visual, "snapshot", side_effect=pending.append), patch.object(w, "copy_word") as copy:
            w.copy_current_word()
            w.editor.setPlainText("new")
            self.assertEqual(len(pending), 1)
            pending[0]("old")
            copy.assert_not_called()
            self.assertEqual(w.editor.toPlainText(), "new")

    def test_late_result(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.w
        w.image = object()
        token = w.begin_recognition()
        w.ocr_result.setPlainText("manual")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            w.finish_recognition(token, "late")
        self.assertEqual(w.ocr_result.toPlainText(), "manual")
        w.begin_recognition()
        w.finish_recognition(token, "obsolete")
        self.assertEqual(w.ocr_result.toPlainText(), "manual")
