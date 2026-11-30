# PyInstaller spec: one windowed app for Windows (kitbag.exe) and macOS (kitbag.app).
# Build from the repository root:  pyinstaller packaging/kitbag.spec
import re
import sys
from PyInstaller.utils.hooks import collect_submodules

root = SPECPATH + "/.."
with open(root + "/src/kitbag/__init__.py", encoding="utf-8") as fh:
    VERSION = re.search(r'__version__ = "([^"]+)"', fh.read()).group(1)
libs = ["ismatch", "samename", "tradename", "spelledout", "wrongkeys", "blackbar", "ghostglyph", "cellsafe"]
hidden = [m for lib in libs for m in collect_submodules(lib)]

a = Analysis(
    [root + "/packaging/launch.py"],
    pathex=[root + "/src"],
    datas=[(root + "/src/kitbag/ui", "kitbag/ui")],
    hiddenimports=hidden + ["kitbag.api", "kitbag.app"],
    excludes=["tkinter", "unittest", "pydoc"],
)
pyz = PYZ(a.pure)
icon = root + ("/packaging/kitbag.icns" if sys.platform == "darwin" else "/packaging/kitbag.ico")

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="kitbag", console=False, icon=icon)
    coll = COLLECT(exe, a.binaries, a.datas, name="kitbag")
    app = BUNDLE(
        coll,
        name="kitbag.app",
        icon=icon,
        bundle_identifier="io.github.realaoss.kitbag",
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.productivity",
        },
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="kitbag", console=False, icon=icon,
              upx=False, version=None)
