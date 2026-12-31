from pathlib import Path
from os import environ
from PyInstaller.utils.hooks import collect_all, collect_submodules

app = Path(SPECPATH).resolve()
data = [(str(app / "config"), "config"), (str(app / "database/migrations"), "database/migrations")]
data += [(str(app / "ui/resources/sprint"), "ui/resources/sprint")]
mp_data, mp_binaries, mp_imports = collect_all("mediapipe")
data += mp_data
hidden = [*mp_imports, "scipy.signal", "scipy.ndimage", "matplotlib.pyplot", "matplotlib.backends.backend_agg",
          "PIL.ImageDraw", "PIL.ImageFont"]
exclusions = ["PyQt6", "PySide2", "PySide6", "streamlit", "fitz", "pymupdf", "pytest", "IPython"]
if environ.get("AI_COACH_BUNDLE_SPRINT") == "1":
    ultralytics_data, ultralytics_bins, ultralytics_modules = collect_all("ultralytics")
    data += ultralytics_data
    mp_binaries += ultralytics_bins
    hidden += [*ultralytics_modules, *collect_submodules("lightgbm"), "onnxruntime", "torch", "sklearn", "joblib"]
else:
    exclusions += ["onnxruntime", "torch", "ultralytics"]

analysis = Analysis(
    [str(app / "main.py")],
    pathex=[str(app.parent), str(app / ".deps")],
    binaries=mp_binaries,
    datas=data,
    hiddenimports=hidden,
    excludes=exclusions,
    noarchive=False,
)
bundle = PYZ(analysis.pure)
exe = EXE(bundle, analysis.scripts, [], exclude_binaries=True, name="AI_COACH_Desktop",
          debug=False, strip=False, upx=False, console=True)
coll = COLLECT(exe, analysis.binaries, analysis.datas, strip=False, upx=False, name="AI_COACH_Desktop")

