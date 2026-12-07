"""Read the Windows client-area animation preference without changing it."""
import ctypes,sys
from PySide6 import QtCore

class Motion(QtCore.QObject):
    changed=QtCore.Signal()
    def __init__(self,parent=None):
        super().__init__(parent);self._enabled=True;self.refresh()
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(3000)
    @QtCore.Property(bool,notify=changed)
    def enabled(self):return self._enabled
    def refresh(self):
        value=True
        if sys.platform=='win32':
            enabled=ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(enabled),0):value=bool(enabled.value)
        if value!=self._enabled:self._enabled=value;self.changed.emit()
    def close(self):self.timer.stop()
