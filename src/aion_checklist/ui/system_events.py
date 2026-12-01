"""Notifications for this application's own Windows message loop."""
import ctypes
from ctypes import wintypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer


def needs_time_refresh(message, wparam=0):
    # WM_POWERBROADCAST: resume critical, suspended or automatic; plus time and
    # settings changes. The periodic UTC check is a fallback on all platforms.
    return (message == 0x0218 and wparam in (0x0006, 0x0007, 0x0012)) or message in (0x001E, 0x001A)


class SystemTimeEvents(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.pending = False
        self.active = True

    def request_refresh(self):
        if self.active and not self.pending:
            self.pending = True
            QTimer.singleShot(0, self.flush)

    def flush(self):
        self.pending = False
        if self.active:
            self.callback()

    def cancel(self):
        self.active = False

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            native_message = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if needs_time_refresh(native_message.message, native_message.wParam):
                self.request_refresh()
        return False, 0
