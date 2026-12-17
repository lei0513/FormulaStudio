import multiprocessing, tempfile, unittest
from pathlib import Path
from app.drafts import Draft
from app.file_io import Conflict


def writer(path, text, barrier, q):
    draft = Draft(path)
    barrier.wait(10)
    try:
        draft.commit(text)
    except Conflict:
        q.put(False)
    else:
        q.put(True)


class DraftTests(unittest.TestCase):
    def test_two_writers(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "draft.tex"
            for initial in (None, "A"):
                if initial:
                    path.write_text(initial)
                q = multiprocessing.Queue()
                barrier = multiprocessing.Barrier(2)
                jobs = [multiprocessing.Process(target=writer, args=(path, t, barrier, q)) for t in "BC"]
                for job in jobs:
                    job.start()
                for job in jobs:
                    job.join(20)
                    self.assertEqual(job.exitcode, 0)
                self.assertEqual(sorted(q.get(timeout=2) for _ in jobs), [False, True])
                self.assertIn(path.read_text(), ["B", "C"])

    def test_occupied_and_failed_replace(self):
        from app.file_io import locked, save_text, version
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "draft.tex"
            path.write_bytes(b"A")
            with locked(path):
                with self.assertRaises(Conflict):
                    with locked(path, timeout=0.02):
                        pass
            with patch.object(Path, "replace", side_effect=OSError):
                with self.assertRaises(OSError):
                    save_text(path, "B", version(b"A"))
            self.assertEqual(path.read_bytes(), b"A")
            self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_invalid_backup_failure(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "draft.tex"
            path.write_bytes(bytes([255]))
            with patch.object(Path, "with_name", side_effect=OSError("denied")):
                slot = Draft(path)
            with self.assertRaises(OSError):
                slot.commit("new")
            self.assertEqual(path.read_bytes(), bytes([255]))

    def test_disabled_restore(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "draft.tex"
            path.write_text("A")
            draft = Draft(path, False)
            draft.commit("")
            self.assertEqual(path.read_text(), "A")
            with self.assertRaises(Conflict):
                draft.commit("B")
            draft.commit("B", confirmed=True)
            self.assertEqual(path.read_text(), "B")
            draft.commit("")
            self.assertEqual(path.read_bytes(), b"")
