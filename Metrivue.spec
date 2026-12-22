# -*- mode: python ; coding: utf-8 -*-
# One analysis/collection, two launchers sharing the same _internal libraries.
from PyInstaller.utils.hooks import collect_data_files

datas = [('examples', 'examples')]
datas += collect_data_files('googleapiclient') + collect_data_files('certifi')
a = Analysis(['metrivue.py'], pathex=[], binaries=[], datas=datas,
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
             excludes=[], noarchive=False)
pyz = PYZ(a.pure)

gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Metrivue',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
          console=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Metrivue-CLI',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
          console=True)
coll = COLLECT(gui, cli, a.binaries, a.datas, strip=False, upx=True, name='Metrivue')
