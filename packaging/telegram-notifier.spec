# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller packaging/telegram-notifier.spec --noconfirm
# Works on Windows and Linux (one-file, windowed executable).
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
src = root / "src"

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(src)],
    datas=collect_data_files("customtkinter") + [
        (str(src / "telegram_notifier" / "i18n" / "locales"), "telegram_notifier/i18n/locales"),
        (str(src / "telegram_notifier" / "resources" / "docker"), "telegram_notifier/resources/docker"),
        (str(src / "telegram_notifier" / "resources" / "tutorial"), "telegram_notifier/resources/tutorial"),
    ],
    hiddenimports=["PIL._tkinter_finder", "zstandard"],
    excludes=["numpy", "matplotlib"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="telegram-notifier",
    console=False,
    upx=False,
)
