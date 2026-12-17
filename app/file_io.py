from contextlib import contextmanager
import hashlib, os, tempfile, time
from pathlib import Path


class Conflict(OSError):
    pass


def version(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def contents(path):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None


@contextmanager
def locked(path, timeout=2):
    import msvcrt

    key = version(os.path.normcase(str(Path(path).resolve())).encode())
    root = Path(tempfile.gettempdir()) / "FormulaStudio-locks"
    root.mkdir(exist_ok=True)
    with (root / key).open("a+b") as stream:
        stream.seek(0)
        deadline = time.monotonic() + timeout
        while True:
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise Conflict(f"文件正在使用，请重试：{path}") from exc
                time.sleep(0.025)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


@contextmanager
def prepared(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        yield temp
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def save_text(path, text, expected):
    path = Path(path)
    data = text.encode("utf-8")
    with locked(path):
        current = contents(path)
        if current == data:
            return version(data)
        if version(current) != expected:
            raise Conflict(f"文件已变化，请重新读取或另存：{path}")
        with prepared(path, data):
            pass
    return version(data)
