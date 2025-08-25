# app_ci.spec — for CI builds
block_cipher = None
from PyInstaller.utils.hooks import collect_submodules

hidden = []
def add(pkg):
    try:
        hidden.extend(collect_submodules(pkg))
    except Exception:
        pass

for pkg in ["streamlit","numpy","pandas","pyarrow","scipy","altair","pydeck","watchdog","tornado","validators","blinker","protobuf"]:
    add(pkg)

a = Analysis(['run_app.py'],
             pathex=[],
             binaries=[],
             datas=[('app.py','.'),('accmetrics_core.py','.'),('requirements.txt','.'),('README.md','.')],
             hiddenimports=hidden,
             hookspath=[],
             runtime_hooks=[],
             excludes=['tkinter','test','pytest','matplotlib.tests','numpy.tests','pandas.tests'],
             noarchive=False)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(pyz, a.scripts, a.binaries, a.zipfiles, a.datas, name='AccMetrics', debug=False, strip=False, upx=False, console=False, icon=None)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name='AccMetrics')
