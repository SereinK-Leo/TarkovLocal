"""Screenshot cleanup and explicit raid-stage notifications for the Qt app."""
import queue,threading,time
from pathlib import Path
from PySide6 import QtCore
from location_io import parse_filename
from raid_alerts import play_tone

def delete_matched(folder,name,stamp,size=None,identity=None):
    root=Path(folder).resolve();candidate=root/name
    if Path(name).name!=name or not parse_filename(name) or candidate.is_symlink():return False
    try:
        path=candidate.resolve();stat=path.stat()
        if path.parent!=root or path.suffix.lower() not in ('.png','.jpg','.jpeg') or stat.st_mtime_ns!=stamp or (size is not None and stat.st_size!=size) or (identity is not None and stat.st_ino!=identity):return False
        path.unlink();return True
    except OSError:return False

class RuntimeServices(QtCore.QObject):
    changed=QtCore.Signal()
    def __init__(self,bridge,enabled):
        super().__init__(bridge);self.bridge=bridge;self.enabled=enabled;self.message='';self.count=0;self.busy=False;self.events=queue.Queue();self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(200)
    @QtCore.Property('QVariantMap',notify=changed)
    def state(self):return dict(autoDelete=self.bridge.config.get('auto_delete_screenshots',True),sounds=self.bridge.config.get('raid_sounds',True),volume=self.bridge.config.get('raid_volume',65),message=self.message,busy=self.busy,deleted=self.count)
    @QtCore.Slot(str,bool)
    def setOption(self,key,value):
        if key in ('auto_delete_screenshots','raid_sounds'):self.bridge.config[key]=value;self.bridge.save();self.changed.emit()
    @QtCore.Slot(int)
    def setVolume(self,value):self.bridge.config['raid_volume']=max(0,min(100,value));self.bridge.save();self.changed.emit()
    @QtCore.Slot(str)
    def previewTone(self,stage):
        if stage in ('connected','started'):play_tone(stage,self.state['volume'])
    def consume(self,position):
        if not self.enabled or not self.state['autoDelete'] or not position.get('screenshotName') or self.bridge.position.get('outside'):return
        if Path(position['screenshotFolder']).resolve()!=Path(self.bridge.screenshotFolder).resolve():return
        if delete_matched(position['screenshotFolder'],position['screenshotName'],position['screenshotStamp'],position.get('screenshotSize'),position.get('screenshotIdentity')):self.count+=1;self.message=f'已安全清理 {self.count} 张定位截图';self.changed.emit()
    def raid(self,event):
        if event.get('map') and self.bridge.autoMap and self.bridge.data['key']!=event['map']:self.bridge.selectMap(event['map'])
        self.message=('开始加载对局地图' if event.get('source')=='loading' else '已连接游戏服务器') if event['stage']=='connected' else '已正式进入地图'
        if self.state['sounds'] and self.enabled:play_tone(event['stage'],self.state['volume'])
        self.changed.emit()
    @QtCore.Slot()
    def cleanHistory(self):
        if self.busy:return
        if not self.bridge.screenshotFolder:self.message='请先选择截图目录';self.changed.emit();return
        self.busy=True;folder=self.bridge.screenshotFolder;self.changed.emit()
        def worker():
            count=0
            try:
                for path in Path(folder).iterdir():
                    if path.is_file() and not path.is_symlink() and parse_filename(path.name):
                        s=path.stat();count+=int(delete_matched(folder,path.name,s.st_mtime_ns,s.st_size,s.st_ino))
                self.events.put(f'历史定位截图已清理 {count} 张')
            except OSError as e:self.events.put('清理未完成：'+str(e))
        threading.Thread(target=worker,daemon=True,name='Qt screenshot cleanup').start()
    def poll(self):
        if not self.events.empty():self.message=self.events.get();self.busy=False;self.changed.emit()
    def close(self):self.timer.stop()
