# PyInstaller spec for the artist-friendly GUI build.
#
# Build:   pyinstaller build.spec --clean --noconfirm
# Output:  dist/PSD Layer Extractor.exe  (Windows)
#          dist/PSD Layer Extractor.app  (Mac)

from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []
for pkg in ("psd_tools", "tkinterdnd2"):
    t_datas, t_binaries, t_hiddenimports = collect_all(pkg)
    datas += t_datas
    binaries += t_binaries
    hiddenimports += t_hiddenimports


a = Analysis(
    ["gui.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # The GUI only needs psd-tools + pillow + tkinter. Explicitly exclude
    # unrelated heavy packages that may exist in the dev venv (torch,
    # transformers, opencv, etc. from other projects) so the bundle doesn't
    # balloon from a few MB to hundreds of MB.
    excludes=[
        "torch",
        "torchvision",
        "torchaudio",
        "transformers",
        "tokenizers",
        "safetensors",
        "huggingface_hub",
        "cv2",
        "scipy",
        "matplotlib",
        "IPython",
        "notebook",
        "jupyter",
        "jupyter_client",
        "jupyter_core",
        "pandas",
        "sympy",
        "sklearn",
        "tensorboard",
        "networkx",
        "simple_lama_inpainting",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PSD Layer Extractor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,        # windowed GUI — no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
