# -*- coding: utf-8 -*-
"""Local OAuth token persistence: Windows user DPAPI, POSIX owner-only fallback."""

import ctypes
import json
import os
import stat
import tempfile
from pathlib import Path

# Keep token.json path for the existing forget-login and transfer safeguards.
# A versioned binary marker distinguishes encrypted files from legacy JSON.
_MAGIC = b"METRIVUE-DPAPI-1\n"
_LIMIT = 1024 * 1024


class TokenStorageError(RuntimeError):
    """A safe-to-display failure; never include token data or OS details."""


def _windows():
    return os.name == "nt"


def _dpapi(payload, protect):
    """Protect or unprotect via Windows DPAPI, current user (not machine scope)."""
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    # The second argument differs: input description vs. optional output description.
    fn.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR if protect else ctypes.c_void_p,
                   ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    backing = ctypes.create_string_buffer(payload, len(payload))
    source = Blob(len(payload), ctypes.cast(backing, ctypes.POINTER(ctypes.c_ubyte)))
    result = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only; no CRYPTPROTECT_LOCAL_MACHINE.
        if not fn(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(result)):
            raise OSError("DPAPI failed")
        if not result.pbData or not result.cbData or result.cbData > _LIMIT:
            raise OSError("DPAPI result invalid")
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        if result.pbData:
            if not protect:
                ctypes.memset(result.pbData, 0, result.cbData)
            kernel.LocalFree(result.pbData)
        ctypes.memset(backing, 0, len(payload))


def load_token(path):
    """Return (authorized-user info, needs rewrite), or (None, False) for no token.

    A corrupt/unreadable encrypted token is never silently discarded or overwritten.
    An intentionally reset local login can start from scratch via Forget local login.
    """
    path = Path(path)
    try:
        with path.open("rb") as stream:
            raw = stream.read(_LIMIT + 1)
            permissions = stat.S_IMODE(os.fstat(stream.fileno()).st_mode)
    except FileNotFoundError:
        return None, False
    except OSError:
        raise TokenStorageError("Yerel Google oturumu okunamadı. Dosya izinlerini kontrol edin.") from None
    if len(raw) > _LIMIT:
        raise TokenStorageError("Yerel Google oturumu beklenenden büyük; dosya değiştirilmedi.")
    protected = raw.startswith(_MAGIC)
    if protected:
        if not _windows():
            raise TokenStorageError("Google oturumu Windows kullanıcısına bağlı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.")
        try:
            payload = _dpapi(raw[len(_MAGIC):], False)
        except Exception:
            raise TokenStorageError("Şifreli Google oturumu açılamadı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.") from None
    else:
        # Unknown binary format may be a damaged DPAPI header. Do not overwrite it.
        if not raw.lstrip().startswith(b"{"):
            raise TokenStorageError("Yerel Google oturumu biçimi tanınmadı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.")
        payload = raw
    try:
        info = json.loads(payload)
        if not isinstance(info, dict):
            raise ValueError
    except (ValueError, UnicodeError):
        if protected:
            raise TokenStorageError("Şifreli Google oturumu geçersiz; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.") from None
        # Legacy invalid JSON was already unusable; retain until successful relogin.
        return None, False
    return info, not protected and (_windows() or permissions != 0o600)


def save_token(path, serialized):
    """Atomically replace token; never write plaintext on Windows, even on failure."""
    temp = None
    try:
        payload = serialized.encode("utf-8")
        if not isinstance(json.loads(payload), dict) or len(payload) > _LIMIT:
            raise ValueError("Invalid token")
        if _windows():
            payload = _MAGIC + _dpapi(payload, True)
        if len(payload) > _LIMIT:
            raise ValueError("Token too large")
        # Encrypt before creating any file. mkstemp creates mode 0600 on POSIX.
        path = Path(path)
        with tempfile.NamedTemporaryFile("wb", prefix=".token-", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            if not _windows():
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except Exception:
        raise TokenStorageError("Yerel Google oturumu güvenli biçimde kaydedilemedi; mevcut dosya değiştirilmedi.") from None
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
