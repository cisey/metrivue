"""Explicit, non-destructive migration between portable app folders."""
import os
import shutil
import stat
from pathlib import Path

SETTINGS = ("site_profiles.json", "ui_settings.json", "ayarlar.json")
DATABASES = ("tracking.sqlite3", "traffic_pilot.sqlite3")
REPORT_SUFFIXES = {".csv", ".md", ".html", ".txt"}
# Unknown JSON, executables, logs and credentials are deliberately not copied.


def _kind(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Bağlantı veya yönlendirilmiş klasör aktarılmaz: " + path.name)
    if stat.S_ISDIR(info.st_mode):
        return "dir"
    if stat.S_ISREG(info.st_mode):
        return "file"
    raise ValueError("Desteklenmeyen dosya türü: " + path.name)


def _output_files(source):
    root = source / "ciktilar"
    if _kind(root) is None:
        return
    if _kind(root) != "dir":
        raise ValueError("ciktilar bir klasör olmalı.")
    for database in DATABASES:
        for suffix in ("-wal", "-shm", "-journal"):
            if _kind(root / (database + suffix)) is not None:
                raise ValueError("Eski tarama veritabanı açık olabilir. Eski uygulamayı kapatıp tekrar deneyin.")
    # Only report files and the two known history databases.
    for folder, dirs, files in os.walk(root, followlinks=False):
        current = Path(folder)
        for name in dirs:
            _kind(current / name)
        for name in files:
            path = current / name
            if path.suffix.lower() in REPORT_SUFFIXES or (current == root and name in DATABASES):
                if _kind(path) == "file":
                    yield path.relative_to(source)


def transfer_local_data(source, target):
    """Copy known local data to a fresh folder; never merge or replace files.

    The old application must be closed. The caller must reload the new app
    afterwards. On a normal I/O failure, remove only files created by this call.
    """
    source, target = Path(source).resolve(strict=True), Path(target).resolve(strict=True)
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("Eski ve yeni uygulama ayrı klasörlerde olmalı.")
    if not source.is_dir() or not target.is_dir():
        raise ValueError("Uygulama klasörü seçin.")
    for name in SETTINGS:
        if _kind(target / name) is not None:
            raise ValueError("Yeni klasörde yerel veri var. Üzerine yazılmadı; temiz bir sürüm klasörü kullanın.")
    out = target / "ciktilar"
    kind = _kind(out)
    if kind is not None:
        if kind != "dir":
            raise ValueError("Yeni klasörde çıktılar var. Temiz bir sürüm klasörü kullanın.")
        for folder, dirs, files in os.walk(out, followlinks=False):
            current = Path(folder)
            for name in dirs:
                _kind(current / name)
            if files:
                raise ValueError("Yeni klasörde çıktılar var. Temiz bir sürüm klasörü kullanın.")
    files = []
    for name in SETTINGS:
        kind = _kind(source / name)
        if kind == "file":
            files.append(Path(name))
        elif kind is not None:
            raise ValueError("Ayar dosyası geçersiz: " + name)
    files.extend(_output_files(source))
    if not files:
        raise ValueError("Aktarılabilecek Metrivue verisi bulunamadı.")
    # Check profile schema before copying (preserves immutable tracking IDs).
    if Path("site_profiles.json") in files:
        from .site_profiles import ProfileStore
        ProfileStore(source / "site_profiles.json")
    created, folders = [], []
    try:
        for relative in files:
            dest = target / relative
            for parent in reversed(dest.parents):
                if parent == target or target not in parent.parents:
                    continue
                kind = _kind(parent)
                if kind is None:
                    parent.mkdir()
                    folders.append(parent)
                elif kind != "dir":
                    raise ValueError("Hedef klasör geçersiz.")
            if _kind(source / relative) != "file":
                raise ValueError("Kaynak dosya değişti; aktarım durduruldu.")
            with (source / relative).open("rb") as src, dest.open("xb") as dst:
                created.append(dest)
                shutil.copyfileobj(src, dst)
    except (OSError, ValueError):
        for path in reversed(created):
            path.unlink()
        for folder in reversed(folders):
            folder.rmdir()
        raise
    return len(created)
