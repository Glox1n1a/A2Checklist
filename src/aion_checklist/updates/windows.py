"""Windows process handles and a maintenance mutex; no elevation or forced app exit."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from hashlib import sha256
import os
from pathlib import Path

from .protocol import UpdateError


def kernel():
    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    lib.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    lib.CreateMutexW.restype = wintypes.HANDLE
    lib.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    lib.OpenProcess.restype = wintypes.HANDLE
    lib.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    lib.CloseHandle.argtypes = (wintypes.HANDLE,)
    lib.ReleaseMutex.argtypes = (wintypes.HANDLE,)
    lib.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    return lib


@contextmanager
def maintenance(root):
    name = 'Local\\Glox.A2Checklist.Update.' + sha256(str(Path(root).resolve()).casefold().encode()).hexdigest()[:24]
    lib = kernel()
    handle = lib.CreateMutexW(None, False, name)
    acquired = False
    try:
        if not handle or lib.WaitForSingleObject(handle, 0) not in (0, 0x80):
            raise UpdateError('An update is already running')
        acquired = True
        yield
    finally:
        if acquired:
            lib.ReleaseMutex(handle)
        if handle:
            lib.CloseHandle(handle)


def maintenance_active(root):
    if os.name != 'nt':
        return False
    try:
        with maintenance(root):
            return False
    except UpdateError:
        return True


class ParentProcess:
    def __init__(self, pid, expected):
        self.lib = kernel()
        self.handle = self.lib.OpenProcess(0x100000 | 0x1000, False, pid)
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buffer))
            if not self.handle or not self.lib.QueryFullProcessImageNameW(self.handle, 0, buffer, ctypes.byref(size)):
                raise UpdateError('The application process could not be verified')
            if Path(buffer.value).resolve() != Path(expected).resolve():
                raise UpdateError('Wrong application process')
        except Exception:
            self.close()
            raise

    def wait(self, seconds=60):
        if self.lib.WaitForSingleObject(self.handle, int(seconds * 1000)) != 0:
            raise UpdateError('The application did not close')

    def close(self):
        if self.handle:
            self.lib.CloseHandle(self.handle)
            self.handle = None


def notify(message):
    ctypes.windll.user32.MessageBoxW(None, message, 'A2Checklist', 0x10)


def file_version(path):
    """Read the fixed PE product version, without an SDK or external process."""
    lib = ctypes.WinDLL('version', use_last_error=True)
    lib.GetFileVersionInfoSizeW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD))
    lib.GetFileVersionInfoW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    lib.VerQueryValueW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT))
    ignored = wintypes.DWORD()
    size = lib.GetFileVersionInfoSizeW(str(path), ctypes.byref(ignored))
    buffer = ctypes.create_string_buffer(size)
    pointer, length = ctypes.c_void_p(), wintypes.UINT()
    if (not size or not lib.GetFileVersionInfoW(str(path), 0, size, buffer)
            or not lib.VerQueryValueW(buffer, '\\', ctypes.byref(pointer), ctypes.byref(length))):
        raise UpdateError('Missing executable version')
    values = ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD * 13)).contents
    return f'{values[4] >> 16}.{values[4] & 65535}.{values[5] >> 16}'
