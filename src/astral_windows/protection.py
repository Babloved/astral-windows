"""Windows DPAPI, область текущего пользователя."""

import base64
import ctypes as ct
from ctypes import wintypes


class Blob(ct.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ct.c_void_p)]


def _convert(data: bytes, decrypt: bool) -> bytes:
    buf = ct.create_string_buffer(data)
    source = Blob(len(data), ct.addressof(buf))
    result = Blob()
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    # CRYPTPROTECT_UI_FORBIDDEN
    if not fn(ct.byref(source), None, None, None, None, 1, ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(result.data, result.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(result.data))


def protect(value: str) -> str:
    return base64.b64encode(_convert(value.encode(), False)).decode("ascii")


def unprotect(value: str) -> str:
    return _convert(base64.b64decode(value, validate=True), True).decode("utf-8")
