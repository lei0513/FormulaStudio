"""Validate installed OpenType math fonts used for copying and export."""
import os
from pathlib import Path
from functools import lru_cache
from fontTools.ttLib import TTFont,TTCollection

def font_files(family):
    import winreg
    seen=set()
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:key=winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')
        except OSError:continue
        with key:
            i=0
            while True:
                try:name,value,_=winreg.EnumValue(key,i);i+=1
                except OSError:break
                if family.casefold() not in name.casefold():continue
                path=Path(value)
                if not path.is_absolute():path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/path
                if path.exists() and path not in seen:seen.add(path);yield path

@lru_cache(maxsize=8)
def validate_math_font(family):
    family=family.strip()
    if not family:raise ValueError('数学字体不能为空')
    for path in font_files(family):
        collection=TTCollection(str(path),lazy=True) if path.suffix.lower() in ('.ttc','.otc') else None
        fonts=collection.fonts if collection else [TTFont(str(path),lazy=True)]
        try:
            for font in fonts:
                names={n.toUnicode().casefold() for n in font['name'].names if n.nameID in (1,4,6,16)}
                if family.casefold() not in names or 'MATH' not in font:continue
                return family
        finally:
            for font in fonts:font.close()
    raise ValueError(f'字体“{family}”未安装或不含 OpenType MATH 数学排版表，请先安装该数学字体后再保存。')
