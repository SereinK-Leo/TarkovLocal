"""Bounded, read-only path discovery and persistent first-use decisions."""
import json,os,queue,threading
from pathlib import Path
from PySide6 import QtCore

def discover(extra=(),home=None,roots=None):
    home=Path(home or Path.home()); candidates=list(extra); documents=[home/'Documents']
    if roots is None:
        roots=[Path(f'{letter}:/') for letter in 'CDEFGH' if Path(f'{letter}:/').is_dir()]
        if os.name=='nt':
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
                    documents.insert(0,Path(os.path.expandvars(winreg.QueryValueEx(key,'Personal')[0])))
            except OSError:pass
            for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
                for name in (r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\EscapeFromTarkov',r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\EscapeFromTarkov'):
                    try:
                        with winreg.OpenKey(hive,name) as key:candidates.append(winreg.QueryValueEx(key,'InstallLocation')[0])
                    except OSError:pass
    # Launcher settings are small JSON files, not a recursive disk search.
    for base in (home/'AppData/Roaming/Battlestate Games/BsgLauncher',home/'AppData/Local/BsgLauncher'):
        for name in ('settings','settings.json'):
            try:
                file=base/name
                if file.stat().st_size>2_000_000:continue
                value=json.loads(file.read_text(encoding='utf-8-sig'))
                def visit(v,depth=0):
                    if depth>8:return
                    if isinstance(v,dict):
                        for k,item in v.items():
                            if isinstance(item,str) and ('path' in k.lower() or 'dir' in k.lower()):candidates.append(item)
                            else:visit(item,depth+1)
                    elif isinstance(v,list):
                        for item in v:visit(item,depth+1)
                visit(value)
            except (OSError,ValueError):pass
    for root in roots:
        for relative in ('Battlestate Games/EFT','Battlestate Games/Escape from Tarkov','Escape from Tarkov','EscapeFromTarkov','Games/EFT','Games/Escape from Tarkov','EFT','Program Files/Battlestate Games/EFT','Program Files (x86)/Battlestate Games/EFT'):
            candidates.append(Path(root)/relative)
    shots=[];logs=[]
    def add(items,path):
        try:
            path=Path(path)
            if path.is_dir() and str(path.resolve()) not in items:items.append(str(path.resolve()))
        except OSError:pass
    for doc in documents:add(shots,doc/'Escape from Tarkov/Screenshots')
    for value in candidates:
        if not value:continue
        path=Path(value)
        if path.suffix.lower()=='.exe':path=path.parent
        if path.name.lower()=='logs':add(logs,path)
        else:add(logs,path/'Logs')
        if path.name.lower()=='screenshots':add(shots,path)
        else:add(shots,path/'Screenshots')
    def newest(path):
        try:return Path(path).stat().st_mtime
        except OSError:return 0
    return dict(shots=sorted(shots,key=newest,reverse=True),logs=sorted(logs,key=newest,reverse=True))

class FirstUse(QtCore.QObject):
    changed=QtCore.Signal()
    def __init__(self,bridge,fresh,enabled):
        super().__init__(bridge);self.bridge=bridge;self.fresh=bridge.config.get("first_use_pending",fresh);self.enabled=enabled;self.busy=False;self.message='';self.candidates=dict(shots=[],logs=[]);self.queue=queue.Queue();self.closed=False
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(200)
        bridge.optionsChanged.connect(self.changed.emit)
        self.retry=QtCore.QTimer(self);self.retry.setInterval(30000);self.retry.timeout.connect(lambda:self.detect() if not (self.state['shotsReady'] and self.state['logsReady']) else None)
        if enabled:self.retry.start();QtCore.QTimer.singleShot(600,self.detect)
    @QtCore.Property('QVariantMap',notify=changed)
    def state(self):
        c=self.bridge.config
        return dict(welcome=self.fresh and not c.get('first_use_done',False),busy=self.busy,message=self.message,shots=self.candidates['shots'],logs=self.candidates['logs'],shotsReady=Path(c.get('screenshot_folder','!missing!')).is_dir(),logsReady=Path(c.get('log_folder','!missing!')).is_dir(),hudHint=not c.get('hud_help_seen',False))
    @QtCore.Slot()
    def detect(self):
        if self.closed or self.busy:return
        self.busy=True;self.message='正在检测游戏目录…';self.changed.emit()
        extra=[self.bridge.config.get(k,'') for k in ('game_folder','log_folder','screenshot_folder')]
        def worker():
            try:self.queue.put(discover(extra))
            except Exception:self.queue.put(dict(shots=[],logs=[]))
        threading.Thread(target=worker,daemon=True,name='Game directory detection').start()
    def poll(self):
        if self.queue.empty() or self.closed:return
        self.candidates=self.queue.get();self.busy=False
        for key,items,setter in [('screenshot_folder',self.candidates['shots'],self.bridge.setScreenshotFolder),('log_folder',self.candidates['logs'],self.bridge.setLogFolder)]:
            if not Path(self.bridge.config.get(key,'!missing!')).is_dir() and len(items)==1:
                setter(items[0])
        self.message='检测完成；多个候选请自行选择，未找到时可选择游戏目录。';self.changed.emit()
    @QtCore.Slot(str)
    def chooseGame(self,value):
        try:path=self.bridge.folder(value)
        except ValueError:self.message='目录不存在，请重新选择';self.changed.emit();return
        self.bridge.config['game_folder']=path
        if (Path(path)/'Logs').is_dir():self.bridge.setLogFolder(str(Path(path)/'Logs'))
        self.bridge.save();self.detect()
    @QtCore.Slot(str)
    def finish(self,mode):
        if mode not in ('PVE','PVP'):return
        self.bridge.setGameMode(mode);self.bridge.config['first_use_done']=True;self.bridge.config['first_use_pending']=False;self.bridge.save();self.changed.emit()
    @QtCore.Slot()
    def dismissHudHelp(self):
        self.bridge.config['hud_help_seen']=True;self.bridge.save();self.changed.emit()
    def close(self):self.closed=True;self.timer.stop();self.retry.stop()
