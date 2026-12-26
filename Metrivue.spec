# -*- mode: python ; coding: utf-8 -*-
# One analysis/collection, two launchers sharing the same _internal libraries.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [('examples', 'examples')]
datas += collect_data_files('googleapiclient') + collect_data_files('certifi')
# Optional Windows IANA data. Each region must be importable via resources.
datas += collect_data_files('tzdata')
timezone_packages = collect_submodules('tzdata')
a = Analysis(['metrivue.py'], pathex=[], binaries=[], datas=datas,
             hiddenimports=timezone_packages, hookspath=[], hooksconfig={}, runtime_hooks=[],
             excludes=[], noarchive=False)
pyz = PYZ(a.pure)

gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Metrivue',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
          console=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Metrivue-CLI',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
          console=True)
coll = COLLECT(gui, cli, a.binaries, a.datas, strip=False, upx=True, name='Metrivue')
