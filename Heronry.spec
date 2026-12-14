# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
hiddenimports += collect_submodules('engine')
# 函数内 import 的东西 PyInstaller 常漏，显式钉住
hiddenimports += ['i18n', 'winreg', 'ssl', '_ssl', 'http.client',
                  'urllib.request', 'urllib.error', 'urllib.parse',
                  'socket', 'base64', 'csv',
                  'subprocess', 'queue', 'shutil', 'wave', 'struct', 'math',
                  'zlib', 'hashlib',
                  # 2.7.0：B 站登录凭据走 Windows 自带的 DPAPI（ctypes 直调），
                  # 写标签要临时文件。这几个都不是 tkinter 依赖，漏了就「点登录就闪退」
                  'ctypes', 'ctypes.wintypes', 'tempfile',
                  # 2.8.0：本地播放走 winmm.dll 的 mciSendStringW（ctypes 直调），
                  # 播放通道是一条常驻线程 + 队列；批量转码要 random（随机播）
                  'random',
                  'tkinter', 'tkinter.ttk', 'tkinter.filedialog', 'tkinter.messagebox']


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[('app.ico', '.'), ('vault_seed.json', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Heronry',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['app.ico'],
)
