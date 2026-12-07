"""Keep the game overlay running while the desktop map is parked."""
from PySide6 import QtCore, QtGui, QtWidgets


class DesktopTray(QtCore.QObject):
    def __init__(self, app, window, hud, bridge):
        super().__init__(app)
        self.app, self.window, self.hud, self.bridge = app, window, hud, bridge
        self.restore_state = window.visibility()
        self.quitting = False
        self.icon = QtWidgets.QSystemTrayIcon(app.windowIcon(), self)
        self.icon.setToolTip('塔科夫 · 本地地图')
        self.menu = QtWidgets.QMenu()
        self.menu.addAction('打开主地图', self.restore)
        self.overlay = self.menu.addAction('显示小地图', self.toggle_hud)
        self.menu.aboutToShow.connect(self.refresh_menu)
        self.menu.addSeparator()
        self.menu.addAction('退出程序', self.quit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        self.icon.show()
        window.visibilityChanged.connect(self.visibility_changed)
        app.aboutToQuit.connect(self.icon.hide)

    def refresh_menu(self):
        self.overlay.setEnabled(self.bridge.packageState['active'])
        self.overlay.setText('隐藏小地图' if self.hud.isVisible() else '显示小地图')

    def toggle_hud(self):
        if self.bridge.packageState['active']:
            self.hud.setVisible(not self.hud.isVisible())

    def activated(self, reason):
        if reason == QtWidgets.QSystemTrayIcon.DoubleClick:
            self.restore()

    def visibility_changed(self, visibility):
        if visibility == QtGui.QWindow.Minimized:
            QtCore.QTimer.singleShot(0, self.park_minimized)
        elif visibility in (QtGui.QWindow.Windowed, QtGui.QWindow.Maximized, QtGui.QWindow.FullScreen):
            self.restore_state = visibility

    def park_minimized(self):
        if self.window.visibility() == QtGui.QWindow.Minimized:
            self.park()

    @QtCore.Slot(result=bool)
    def park(self):
        if (self.quitting or self.app.isSavingSession() or
                not self.icon.isSystemTrayAvailable() or self.icon.icon().isNull()):
            return False
        self.window.hide()
        if not self.bridge.config.get('tray_hint_seen'):
            self.icon.showMessage('塔科夫 · 本地地图', '主地图已收至托盘。双击图标可打开，右键可退出。')
            self.bridge.config['tray_hint_seen'] = True
            self.bridge.save()
        return True

    @QtCore.Slot()
    def restore(self):
        if not self.window.isVisible() or self.window.visibility() == QtGui.QWindow.Minimized:
            if self.restore_state == QtGui.QWindow.Maximized:
                self.window.showMaximized()
            elif self.restore_state == QtGui.QWindow.FullScreen:
                self.window.showFullScreen()
            else:
                self.window.showNormal()
        self.window.raise_()
        self.window.requestActivate()

    def quit(self):
        self.quitting = True
        self.app.quit()
