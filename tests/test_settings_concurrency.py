import tempfile, unittest, multiprocessing
from pathlib import Path
from unittest.mock import patch
from app.settings import Settings


def submit(path, key, value, barrier, queue):
    s = Settings(path)
    s.values[key] = value
    barrier.wait(15)
    try:
        s.save()
        queue.put(True)
    except OSError:
        queue.put(False)


class SettingsRace(unittest.TestCase):
    def test_merge(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            for keys, results in [([("editor_zoom", 150), ("font", "Other")], [True, True]), ([("editor_zoom", 100), ("editor_zoom", 125)], [False, True])]:
                barrier = multiprocessing.Barrier(2)
                q = multiprocessing.Queue()
                jobs = [multiprocessing.Process(target=submit, args=(p, k, v, barrier, q)) for k, v in keys]
                for j in jobs:
                    j.start()
                for j in jobs:
                    j.join(25)
                    self.assertEqual(j.exitcode, 0)
                self.assertEqual(sorted(q.get(timeout=2) for j in jobs), results)
                self.assertEqual(Settings(p).values["font"], "Other")
                if all(results):
                    self.assertEqual(Settings(p).values["editor_zoom"], 150)

    def test_backup_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            p.write_bytes(b"{")
            with patch("app.settings.shutil.copy2", side_effect=OSError):
                with self.assertRaises(OSError):
                    Settings(p).save()
            self.assertEqual(p.read_bytes(), b"{")
