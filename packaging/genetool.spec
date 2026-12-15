# -*- mode: python ; coding: utf-8 -*-
import glob
import os
import primer3
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Collect primer3 binaries (.pyd C extensions) and python modules explicitly
p3_dir = os.path.dirname(primer3.__file__)
p3_binaries = [(pyd, 'primer3') for pyd in glob.glob(os.path.join(p3_dir, '*.pyd'))]
p3_datas = [(py, 'primer3') for py in glob.glob(os.path.join(p3_dir, '*.py'))]

# Add full src tree of primer3 (includes primer3_config with thermodynamic parameter files)
p3_src_dir = os.path.join(p3_dir, 'src')
if os.path.exists(p3_src_dir):
    p3_datas.append((p3_src_dir, 'primer3/src'))

datas = (
    collect_data_files('Bio')
    # scikit-bio ships data beside its modules and reads it at import time.
    + collect_data_files('skbio')
    + [('../genetool/gui/assets', 'genetool/gui/assets')]
    + p3_datas
)

hiddenimports = (
    collect_submodules('genetool')
    # scikit-bio registers its readers and writers by importing
    # skbio.io.format.* at runtime, so static analysis never sees them and the
    # frozen app failed with "No module named 'skbio.io.format'".
    + collect_submodules('skbio')
    # matplotlib loads an output backend lazily the first time a figure is saved
    # in that format. Only Agg is referenced in code, so saving SVG, PDF or EPS
    # failed with "No module named 'matplotlib.backends.backend_svg'". Collect
    # every backend so no export format can be missing.
    + collect_submodules('matplotlib.backends')
    + ['defusedxml', 'keyring.backends.Windows', 'keyring.backends.chainer']
    + [
        'primer3',
        'primer3.bindings',
        'primer3.argdefaults',
        'primer3.p3helpers',
        'primer3.thermoanalysis',
    ]
)

a = Analysis(
    ['../genetool/gui/app.py'],
    pathex=['..'],
    binaries=p3_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # torch is reached only through skbio's optional GPU probe
    # (skbio/stats/distance/_gpu.py, inside a function). GeneTool is
    # CPU-only, and leaving it in added 3.6 GB to the bundle.
    excludes=[
        'PyQt5',
        'PyQt6',
        'tkinter',
        'torch',
        'torchvision',
        'torchaudio',
        'cupy',
        'numba',
        'pytest',
        'IPython',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GeneTool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='../genetool/gui/assets/icon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='GeneTool',
)
