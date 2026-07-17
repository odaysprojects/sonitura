# PyInstaller spec for Glance.app (menu-bar build). Run via packaging/build.sh
# from the repo root: .venv/bin/python -m PyInstaller packaging/glance.spec
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.getcwd())

with open(os.path.join(ROOT, "VERSION")) as f:
    VERSION = f.read().strip()

datas = [(os.path.join(ROOT, "VERSION"), ".")]
binaries = []
hiddenimports = ["AppKit", "Foundation", "objc"]
# ctranslate2 ships dylibs and faster-whisper ships asset files that PyInstaller's
# static analysis misses; collect everything from both.
for pkg in ("ctranslate2", "faster_whisper"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [os.path.join(ROOT, "menubar.py")],
    pathex=[ROOT],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],  # pointer overlay is terminal-mode only
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="Glance",
    console=False,
    target_arch=None,  # build on the arch you ship (arm64; ctranslate2 has no universal2)
)
coll = COLLECT(exe, a.binaries, a.datas, name="Glance")
app = BUNDLE(
    coll,
    name="Glance.app",
    icon=os.path.join(ROOT, "packaging", "Glance.icns")
    if os.path.exists(os.path.join(ROOT, "packaging", "Glance.icns")) else None,
    bundle_identifier="dev.burnban.glance",
    info_plist={
        "CFBundleName": "Glance",
        "CFBundleDisplayName": "Glance",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSUIElement": True,  # menu-bar app: no Dock icon
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription":
            "Glance listens while you hold the hotkey so you can talk to your screen.",
        "NSAppleEventsUsageDescription":
            "Glance opens Terminal for the guided memory setup.",
        "LSMinimumSystemVersion": "13.0",
    },
)
