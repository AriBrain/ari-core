# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for the standalone ARIbrain app.
#
# One spec for every platform. The build itself is never cross-platform:
# run this on the OS/architecture you want an app for (see
# docs/BUILD_INSTRUCTIONS.md and .github/workflows/build-standalone.yml).
#
#   macOS    -> dist/ARIbrain.app          (arm64 or x86_64, whichever Python you run)
#   Windows  -> dist/ARIbrain/ARIbrain.exe (onedir folder)
#   Linux    -> dist/ARIbrain/ARIbrain     (onedir folder)
import glob
import os
import sys
from importlib.metadata import version as _pkg_version

import ari_application
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

IS_MAC = sys.platform == 'darwin'
IS_WIN = sys.platform == 'win32'

APP_NAME = 'ARIbrain'
try:
    APP_VERSION = _pkg_version('aribrain')
except Exception:
    APP_VERSION = '0.0.0'

package_dir = os.path.dirname(ari_application.__file__)
cython_dir = os.path.join(package_dir, 'cpp_extensions', 'cython_modules')

# Compiled Cython extensions: .so on macOS/Linux, .pyd on Windows.
ext_glob = '*.pyd' if IS_WIN else '*.so'

# Platform icon. Linux has no executable icon concept, PyInstaller ignores it.
if IS_MAC:
    icon_path = os.path.join(package_dir, 'public', 'logo.icns')
elif IS_WIN:
    icon_path = os.path.join(package_dir, 'public', 'logo.ico')
else:
    icon_path = None

# Optional macOS code signing. When ARIBRAIN_CODESIGN_IDENTITY is set (the
# CI workflow does this when the signing secrets exist), PyInstaller signs
# every binary with the hardened runtime and the entitlements below, which
# is what notarization requires. Unset -> ad-hoc signature, as before.
codesign_identity = os.environ.get('ARIBRAIN_CODESIGN_IDENTITY') or None
entitlements_file = (
    os.path.join(SPECPATH, 'packaging', 'entitlements.plist')
    if (IS_MAC and codesign_identity) else None
)

hidden_imports = collect_submodules('ari_application') + [
    'nibabel', 'nilearn', 'scipy', 'pandas', 'numpy',
    'pyqtgraph', 'pyvista', 'pyvistaqt', 'PyQt5',
    'cython', 'dotenv', 'qdarktheme',
    'ari_application.cpp_extensions',
    'ari_application.cpp_extensions.cython_modules',
    'ari_application.cpp_extensions.cython_modules.ARICluster',
    'ari_application.cpp_extensions.cython_modules.hommel',
]

binaries = [
    (ext, 'ari_application/cpp_extensions/cython_modules')
    for ext in glob.glob(os.path.join(cython_dir, ext_glob))
]
if not binaries:
    raise SystemExit(
        f'No compiled Cython extensions ({ext_glob}) found in {cython_dir}. '
        'Run `pip install -e ".[build]"` first.'
    )

# copy_metadata: lets ari_application.app_version() (Help > About) read
# the version in the frozen app, as it does from source.
datas = collect_data_files('ari_application') + copy_metadata('aribrain') + [
    (os.path.join(package_dir, 'resources'), 'ari_application/resources'),
    (os.path.join(package_dir, 'public'), 'ari_application/public'),
    (os.path.join(package_dir, 'cpp_extensions'), 'ari_application/cpp_extensions'),
]

a = Analysis(
    [os.path.join(package_dir, 'main.py')],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX is off on purpose: it is not installed on the CI runners, and it
    # is known to corrupt Qt/VTK shared libraries on Windows.
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=IS_MAC,
    target_arch=None,
    codesign_identity=codesign_identity,
    entitlements_file=entitlements_file,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

if IS_MAC:
    app = BUNDLE(
        coll,
        name=f'{APP_NAME}.app',
        icon=icon_path,
        bundle_identifier='org.aribrain.app',
        info_plist={
            'CFBundleName': APP_NAME,
            'CFBundleDisplayName': APP_NAME,
            'CFBundleVersion': APP_VERSION,
            'CFBundleShortVersionString': APP_VERSION,
            'NSHighResolutionCapable': True,
            # Minimum macOS; must match MACOSX_DEPLOYMENT_TARGET used when
            # compiling the Cython extensions, or the .so files refuse to
            # load on older systems than the build machine.
            'LSMinimumSystemVersion': os.environ.get('MACOSX_DEPLOYMENT_TARGET', '11.0'),
        },
    )
