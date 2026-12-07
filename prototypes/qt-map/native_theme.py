"""Native Windows caption colors, preserving the system frame and hit testing."""
import ctypes,sys,os
from PySide6 import QtCore,QtGui,QtQuick

def colorref(value):
    c=QtGui.QColor(value);return c.red() | (c.green()<<8) | (c.blue()<<16)

def transparency_allowed():
    if sys.platform!='win32' or sys.getwindowsversion().build<22621:return False
    import winreg
    class Contrast(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint),('flags',ctypes.c_uint),('scheme',ctypes.c_void_p)]
    high=Contrast();high.size=ctypes.sizeof(high)
    if not ctypes.windll.user32.SystemParametersInfoW(0x0042,high.size,ctypes.byref(high),0) or high.flags&1:return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return bool(winreg.QueryValueEx(key,'EnableTransparency')[0])
    except OSError:return False

class Margins(ctypes.Structure):
    _fields_=[('left',ctypes.c_int),('right',ctypes.c_int),('top',ctypes.c_int),('bottom',ctypes.c_int)]

class NativeTheme(QtCore.QObject):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.busy=False;self.results={};self.bridge=None;self.watched=set();self.policy=False;self.mica_composition=bool(os.environ.get('QT_QPA_DISABLE_REDIRECTION_SURFACE')=='1' and os.environ.get('QSG_RHI_BACKEND','d3d11') in ('d3d11','d3d12') and os.environ.get('QT_QUICK_BACKEND')!='software')
        self.enabled=sys.platform=='win32' and app.platformName()=='windows'
        if self.enabled:
            self.dwm=ctypes.WinDLL('dwmapi');self.dwm.DwmSetWindowAttribute.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint];self.dwm.DwmSetWindowAttribute.restype=ctypes.c_long
            self.dwm.DwmExtendFrameIntoClientArea.argtypes=[ctypes.c_void_p,ctypes.POINTER(Margins)];self.dwm.DwmExtendFrameIntoClientArea.restype=ctypes.c_long
            app.installEventFilter(self)
        self.timer=QtCore.QTimer(self);self.timer.setInterval(2500);self.timer.timeout.connect(self.refresh_policy)
        if self.enabled:self.timer.start()
    def bind(self,bridge):
        self.bridge=bridge;bridge.optionsChanged.connect(self.apply_all);self.policy=self.enabled and transparency_allowed()
    def refresh_policy(self):
        policy=self.enabled and transparency_allowed()
        if policy!=self.policy:self.policy=policy;self.apply_all()
    @QtCore.Slot()
    def apply_all(self):
        for window in self.app.allWindows():
            if isinstance(window,QtQuick.QQuickWindow) and window.isVisible():self.apply(window)
    def apply(self,window):
        if not self.enabled or self.busy or not isinstance(window,QtQuick.QQuickWindow) or window.flags() & QtCore.Qt.FramelessWindowHint:return {}
        self.busy=True
        try:
            if id(window) not in self.watched:
                self.watched.add(id(window));window.sceneGraphInitialized.connect(self.apply_all,QtCore.Qt.QueuedConnection)
            hwnd=int(window.winId());result={}
            role=window.property('materialRole')
            # Only the main shell exposes DWM; content windows stay opaque.
            wants=bool(role=='base' and window.objectName()=='prototypeWindow' and self.policy and self.mica_composition)
            for attr,value in [(20,1),(34,0xfffffffe),(35,0xffffffff if wants else colorref('#202927')),(36,colorref('#e4e9dd')),(33,2)]:
                item=ctypes.c_uint(value);result[attr]=self.dwm.DwmSetWindowAttribute(hwnd,attr,ctypes.byref(item),ctypes.sizeof(item))
            if role=='base':
                item=ctypes.c_uint(2 if wants else 1)
                result[38]=self.dwm.DwmSetWindowAttribute(hwnd,38,ctypes.byref(item),ctypes.sizeof(item))
                applied=wants and result[38]==0
                margin=Margins(*([-1]*4 if applied else [0]*4))
                result['frame']=self.dwm.DwmExtendFrameIntoClientArea(hwnd,ctypes.byref(margin))
                applied=applied and result['frame']==0
                if not applied:
                    item=ctypes.c_uint(1);self.dwm.DwmSetWindowAttribute(hwnd,38,ctypes.byref(item),ctypes.sizeof(item))
                    margin=Margins(0,0,0,0);self.dwm.DwmExtendFrameIntoClientArea(hwnd,ctypes.byref(margin))
                    caption=ctypes.c_uint(colorref('#202927'));self.dwm.DwmSetWindowAttribute(hwnd,35,ctypes.byref(caption),4)
                window.setProperty('materialApplied',applied)
            self.results[window.objectName()]=result;return result
        except (OSError,RuntimeError,ValueError):return {}
        finally:self.busy=False
    def eventFilter(self,obj,event):
        if event.type() in (QtCore.QEvent.Show,QtCore.QEvent.WinIdChange,QtCore.QEvent.WindowActivate,QtCore.QEvent.WindowDeactivate):self.apply(obj)
        return False

def configure(app,icon_path):
    if app.platformName()=="windows" and os.environ.get("QT_QPA_DISABLE_REDIRECTION_SURFACE")=="1":QtQuick.QQuickWindow.setDefaultAlphaBuffer(True)
    icon=QtGui.QIcon(str(icon_path));app.setWindowIcon(icon)
    if sys.platform=='win32':
        try:ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('TarkovLocal.Desktop.Map')
        except (AttributeError,OSError):pass
    app._native_theme=NativeTheme(app)
    return app._native_theme
