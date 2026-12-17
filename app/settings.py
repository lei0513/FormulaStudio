import json
import logging
import shutil
from app.file_io import locked, prepared, Conflict
from pathlib import Path
from app.hotkey import DEFAULT as DEFAULT_HOTKEY, normalize as normalize_hotkey
from app.runtime import default_model_dir


class Settings:
    def __init__(self, path):
        self.path = Path(path)
        self.values = dict(
            font="Cambria Math",
            device="cpu",
            model_dir=str(default_model_dir()),
            auto_multiline=True,
            show_source=True,
            restore_drafts=True,
            editor_zoom=200,
            office_xsl_dir="",
            hotkey=DEFAULT_HOTKEY,
            hotkey_force=False,
            hotkey_checked=False,
            insert_close_confirm=True,
        )
        self.warning = ""
        self.unreadable = False
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8-sig"))
                if not isinstance(saved, dict):
                    raise ValueError("设置内容必须是 JSON 对象")
                invalid = []
                for key, value in saved.items():
                    if key not in self.values:
                        continue
                    valid = isinstance(value, str) and bool(value.strip())
                    if key in ("auto_multiline", "show_source", "restore_drafts", "hotkey_force", "hotkey_checked", "insert_close_confirm"):
                        valid = type(value) is bool
                    elif key == "editor_zoom":
                        valid = type(value) is int and 75 <= value <= 400
                    elif key == "office_xsl_dir":
                        valid = isinstance(value, str)
                    elif key == "device":
                        valid = value in ("cpu", "cuda")
                    elif key == "hotkey":
                        try:
                            value = normalize_hotkey(value)
                        except ValueError:
                            valid = False
                    if valid:
                        self.values[key] = value.strip() if isinstance(value, str) else value
                    else:
                        invalid.append(key)
                if invalid:
                    raise ValueError("无效设置项：" + ", ".join(invalid))
            except (OSError, ValueError, UnicodeError) as exc:
                self.unreadable = isinstance(exc, OSError)
                self.warning = "部分设置无法读取，已使用默认值；保存时会备份原文件。" + str(exc)
                logging.warning(self.warning)
        self.base = self.values.copy()

    def save(self, apply=None):
        # Save only local edits. Compare against the original snapshot even
        # after another instance has committed unrelated fields.
        from uuid import uuid4

        with locked(self.path):
            disk = Settings(self.path)
            if disk.unreadable or self.unreadable:
                raise OSError("无法读取设置，已保留原文件")
            changed = {k for k, v in self.values.items() if self.base.get(k) != v}
            if changed & {"hotkey", "hotkey_force"}:
                changed.update(("hotkey", "hotkey_force"))
            merged = disk.values.copy()
            for key in changed:
                if disk.values[key] not in (self.base[key], self.values[key]):
                    raise Conflict("设置已被其他窗口修改，请重新读取：" + key)
                merged[key] = self.values[key]
            if disk.warning:
                backup = self.path.with_suffix(".invalid.json")
                if backup.exists():
                    backup = backup.with_name(backup.stem + "-" + uuid4().hex + backup.suffix)
                shutil.copy2(self.path, backup)
            data = json.dumps(merged, ensure_ascii=False, indent=2).encode()
            with prepared(self.path, data):
                if apply:
                    apply()
            self.base.update({k: merged[k] for k in changed})
            self.warning = ""


def validate_fields(values):
    fields = values.copy()
    if "editor_zoom" in fields:
        zoom = fields["editor_zoom"]
        if type(zoom) is not int or not 75 <= zoom <= 400:
            raise ValueError("缩放必须是 75–400 的整数")
    if "office_xsl_dir" in fields:
        office = fields["office_xsl_dir"]
        if not isinstance(office, str):
            raise ValueError("Office 目录必须是字符串")
        office = office.strip()
        if office and not (Path(office) / "MML2OMML.XSL").is_file():
            raise ValueError("指定Office目录中未找到MML2OMML.XSL")
        fields["office_xsl_dir"] = office
    if "hotkey" in fields:
        fields["hotkey"] = normalize_hotkey(fields["hotkey"])
    return fields


def commit_settings(settings, values, register, old_key=None):
    previous = settings.values.copy()
    old = (old_key or previous["hotkey"], previous["hotkey_force"])
    settings.values.update(values)
    new = (settings.values["hotkey"], settings.values["hotkey_force"])
    attempted = False
    detail = ""

    def apply():
        nonlocal attempted, detail
        if new == old:
            return
        if not register:
            raise OSError("引擎未启用热键，请在桌面设置中心修改快捷键")
        attempted = True
        ok, detail = register(*new)
        if not ok:
            raise OSError(detail or "快捷键注册失败")

    try:
        settings.save(apply)
    except Exception as exc:
        settings.values = previous
        if attempted:
            ok, reason = register(*old)
            if not ok:
                raise OSError(f"{exc}。原快捷键恢复失败，当前未启用：{reason}") from exc
        raise
    return detail
