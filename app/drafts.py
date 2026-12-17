"""Per-slot snapshot for desktop and engine writers."""

import logging
from pathlib import Path
from uuid import uuid4
from app.file_io import contents, version, save_text, Conflict


class Draft:
    def __init__(self, path, restore=True):
        self.path = Path(path)
        self.text = ""
        self.error = None
        self.loaded = restore
        self.baseline = None
        try:
            data = contents(self.path)
            self.baseline = version(data)
            if restore and data is not None:
                try:
                    self.text = data.decode("utf-8-sig")
                except UnicodeError:
                    backup = self.path.with_name(self.path.stem + ".invalid-" + uuid4().hex + self.path.suffix)
                    with backup.open("xb") as f:
                        f.write(data)
                    logging.warning("损坏草稿已保留：%s", backup)
        except OSError as exc:
            self.error = exc
            logging.exception("草稿无法读取或备份：%s", self.path)

    def commit(self, text, confirmed=False, force=False):
        if not force and text == self.text:
            return
        if self.error:
            raise OSError(f"无法安全覆盖 {self.path}：{self.error}")
        if not self.loaded and self.baseline is not None and not confirmed:
            if version(text.encode()) != self.baseline:
                raise Conflict(f"已有未加载的草稿：{self.path}")
        self.baseline = save_text(self.path, text, self.baseline)
        self.text = text
        self.loaded = True


def load_draft(path):
    return Draft(path).text


def save_draft(path, text):
    Draft(path).commit(text, force=True)
