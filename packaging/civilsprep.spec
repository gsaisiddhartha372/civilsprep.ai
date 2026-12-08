# PyInstaller spec for Windows, macOS and Linux.
# Run from the repository root:  pyinstaller packaging/civilsprep.spec --noconfirm
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas = [(str(root / "ui"), "ui"), (str(root / "LICENSE"), ".")]
binaries, hiddenimports = [], ["docx", "pypdf", "pypdfium2", "openpyxl", "striprtf.striprtf"]

# OCR: ship RapidOCR with its bundled models, and onnxruntime.
for pkg in ("rapidocr", "onnxruntime"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

if sys.platform == "win32":
    hiddenimports += ["webview.platforms.edgechromium"]
    icon = root / "assets" / "civilsprep.ico"
elif sys.platform == "darwin":
    hiddenimports += ["webview.platforms.cocoa"]
    icon = root / "assets" / "civilsprep.icns"
else:
    hiddenimports += ["webview.platforms.qt", "qtpy", "PySide6.QtWebEngineWidgets"]
    icon = None

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(root)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "pandas", "scipy", "torch", "IPython", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="CivilsPrep.ai",
    icon=str(icon) if icon else None,
    console=False,
    upx=False,
    target_arch=None,  # build on each architecture's own runner
)
coll = COLLECT(exe, a.binaries, a.datas, name="CivilsPrep.ai", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="CivilsPrep.ai.app",
        icon=str(icon),
        bundle_identifier="org.civilsprep.app",
        info_plist={
            "CFBundleShortVersionString": "0.2.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.education",
        },
    )
