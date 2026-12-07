"""One desktop window per user/session; explicitly isolated profiles can run separately."""
import ctypes
from ctypes import wintypes
import hashlib
import mmap
import os
from pathlib import Path
import time

kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
kernel.CreateEventW.restype = wintypes.HANDLE
kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
kernel.CreateMutexW.restype = wintypes.HANDLE
kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
kernel.WaitForSingleObject.restype = wintypes.DWORD
for operation in (kernel.SetEvent, kernel.ReleaseMutex, kernel.CloseHandle):
    operation.argtypes = (wintypes.HANDLE,)
    operation.restype = wintypes.BOOL


class DesktopInstance:
    def __init__(self, profile=None):
        scope = 'desktop' if profile is None else 'profile:'+os.path.normcase(str(Path(profile).resolve()))
        identity = (os.path.normcase(str(Path.home().resolve()))+'\0'+scope).encode('utf8')
        name = 'Local\\TarkovLocal-' + hashlib.sha256(identity).hexdigest()[:32]
        self.notifier = None
        self.primary = False
        self.mutex = self.event = None
        self.owner = mmap.mmap(-1, 4, tagname=name+'-pid')
        try:
            # Create the auto-reset event before electing the owner. A second launch can
            # request activation even while the owner is still importing Qt or loading maps.
            self.event = kernel.CreateEventW(None, False, False, name+'-wake')
            if not self.event:
                raise ctypes.WinError(ctypes.get_last_error())
            self.mutex = kernel.CreateMutexW(None, False, name+'-owner')
            if not self.mutex:
                raise ctypes.WinError(ctypes.get_last_error())
            deadline = time.monotonic()+2
            while True:
                wait = kernel.WaitForSingleObject(self.mutex, 0)
                if wait in (0, 0x80):  # acquired, or a crashed owner abandoned its mutex
                    self.primary = True
                    self.owner[:] = os.getpid().to_bytes(4, 'little')
                    return
                if wait != 0x102:  # WAIT_TIMEOUT means another main thread owns it
                    raise ctypes.WinError(ctypes.get_last_error())
                pid = int.from_bytes(self.owner[:], 'little')
                if pid or time.monotonic() >= deadline:
                    break
                time.sleep(.01)
            if pid:
                ctypes.windll.user32.AllowSetForegroundWindow(wintypes.DWORD(pid))
            if not kernel.SetEvent(self.event):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if not self.primary:
                self.close()

    def bind(self, tray):
        from PySide6.QtCore import QWinEventNotifier
        from shiboken6 import VoidPtr
        self.notifier = QWinEventNotifier(VoidPtr(self.event))
        self.notifier.activated.connect(tray.restore)

    def close(self):
        if self.notifier is not None:
            self.notifier.setEnabled(False)
            self.notifier = None
        if self.primary:
            self.owner[:] = bytes(4)
            kernel.ReleaseMutex(self.mutex)
            self.primary = False
        if self.mutex:
            kernel.CloseHandle(self.mutex)
            self.mutex = None
        if self.event:
            kernel.CloseHandle(self.event)
            self.event = None
        if self.owner is not None:
            self.owner.close()
            self.owner = None
