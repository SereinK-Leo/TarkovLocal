"""Personal markers, straight-line navigation, tracks, portable plan files and HUD preferences."""
import copy,json,math,time,uuid,re,threading
from pathlib import Path
from PySide6 import QtCore,QtGui
from task_catalog import atomic_json
from plan_data import board_data,number

class MapFeatures(QtCore.QObject):
    changed=QtCore.Signal()
    importFinished=QtCore.Signal(object,str)
    renderChanged=QtCore.Signal()
    editRequested=QtCore.Signal('QVariantMap')
    hudRequested=QtCore.Signal(int,float)
    def __init__(self,bridge):
        super().__init__(bridge);self.bridge=bridge;self.path=bridge.config_path.parent/'personal_map.json';self.records={};self.tracks={};self.target='';self.message='';self.error='';self.imported=None;self.last_scope=self.key()
        self.import_busy=False;self.closed=False;self.importFinished.connect(self.finishImport)
        try:self.records=self.validate(json.loads(self.path.read_text(encoding='utf8')))
        except FileNotFoundError:pass
        except Exception as e:self.error='个人标记文件无法读取，保留原文件：'+str(e);self.message=self.error
    @property
    def message(self):return getattr(self,'_message','')
    @message.setter
    def message(self,value):
        self._message=value;self._message_serial=getattr(self,'_message_serial',0)+1
    def key(self):return self.bridge._mode+'/'+self.bridge.data['key']
    def validate(self,value):
        if not isinstance(value,dict) or value.get('schema')!=1 or not isinstance(value.get('records'),dict):raise ValueError('个人标记格式错误')
        known={m['key']:m for m in self.bridge.meta};out={}
        for key,points in value['records'].items():
            mode,mapkey=key.split('/',1)
            if mode not in ('pve','pvp') or mapkey not in known or not isinstance(points,list) or len(points)>1000:raise ValueError('个人标记范围错误')
            floors={f['id'] for f in known[mapkey]['floors']};seen=set();clean=[]
            for p in points:
                if not isinstance(p,dict) or not isinstance(p.get('id'),str) or not p['id'].startswith('personal-') or len(p['id'])!=41 or p['id'] in seen:raise ValueError('标记编号错误')
                if not isinstance(p.get('name'),str) or not p['name'].strip() or len(p['name'])>120 or not isinstance(p.get('note'),str) or len(p['note'])>2000 or p.get('floor') not in floors:raise ValueError('标记名称/楼层错误')
                for field in ('x','y','z'):number(p[field])
                seen.add(p['id']);clean.append(dict({k:p[k] for k in ('id','name','note','x','y','z','floor')},height_estimated=bool(p.get('height_estimated',False)),kind='自定义',source='个人标记',images=[]))
            out[key]=clean
        return out
    def save(self,records):
        if self.error:raise ValueError(self.error)
        clean=self.validate(dict(schema=1,records=records))
        if self.path.exists():self.path.with_name('personal_map.previous.json').write_bytes(self.path.read_bytes())
        atomic_json(self.path,dict(schema=1,records=clean));self.records=clean;self.bridge._query='';self.bridge.setKindEnabled('自定义',True);self.changed.emit()
    def extras(self,mode):return {key.split('/',1)[1]:points for key,points in self.records.items() if key.startswith(mode+'/')}
    @QtCore.Property('QVariantMap',notify=changed)
    def navigation(self):
        point=next((p for p in self.bridge._points if p['id']==self.target),None)
        if not point:return {}
        raw=next((p for p in self.bridge.points_catalog(self.bridge._mode).get(self.bridge.data['key'],[]) if p['id']==self.target),None);position=self.bridge.raw;distance=math.hypot(raw['x']-position['x'],raw['z']-position['z']) if raw and position else None
        return dict(point,name=point['name'],distance=f'{distance:.0f}米 · 直线参考' if distance is not None else '等待截图定位',floor=point['floorName'])
    @QtCore.Property('QVariantList',notify=renderChanged)
    def trail(self):
        if not self.bridge.config.get('show_trail',False):return []
        a,b=self.bridge.data['bounds'];w,h=self.bridge.data['width'],self.bridge.data['height'];floor=self.bridge.data['floorId']
        return [dict(x=(p['x']-a[0])/(b[0]-a[0])*w,y=(p['z']-a[1])/(b[1]-a[1])*h,breakBefore=i==0 or points[i-1]['floor']!=floor) for points in [self.tracks.get(self.key(),[])] for i,p in enumerate(points) if p['floor']==floor]
    @QtCore.Property('QVariantMap',notify=changed)
    def state(self):return dict(message=self.message,messageSerial=self._message_serial,showTrail=self.bridge.config.get('show_trail',False),importBusy=self.import_busy,importReady=self.imported is not None and not self.import_busy,importSummary=self.imported[2] if self.imported else '')
    @QtCore.Property('QVariantMap',notify=changed)
    def hudState(self):return dict(size=self.bridge.config.get('hud_size',330),opacity=self.bridge.config.get('hud_opacity',1.),x=self.bridge.config.get('hud_x',-1),y=self.bridge.config.get('hud_y',-1))
    @QtCore.Slot(int,float)
    def setHud(self,size,opacity):self.bridge.config.update(hud_size=max(220,min(640,size)),hud_opacity=max(.3,min(1.,opacity)));self.bridge.save();self.hudRequested.emit(self.hudState['size'],self.hudState['opacity']);self.changed.emit()
    @QtCore.Slot(float,float,int,float)
    def saveHud(self,x,y,size,opacity):self.bridge.config.update(hud_x=round(x),hud_y=round(y),hud_size=size,hud_opacity=opacity);self.bridge.save();self.changed.emit()
    def position_changed(self):
        p=self.bridge.raw
        if p:
            points=self.tracks.setdefault(self.key(),[]);entry=dict(x=p['x'],z=p['z'],floor=self.bridge.data['floorId'],stamp=p['stamp'])
            if not points or points[-1]['stamp']!=entry['stamp']:points.append(entry);del points[:-2000]
        self.renderChanged.emit();self.changed.emit()
    def scope_changed(self):
        if self.key()!=self.last_scope:self.target='';self.last_scope=self.key()
        self.renderChanged.emit();self.changed.emit()
    @QtCore.Slot(bool)
    def setShowTrail(self,value):self.bridge.config['show_trail']=value;self.bridge.save();self.renderChanged.emit();self.changed.emit()
    @QtCore.Slot()
    def clearTrail(self):self.tracks[self.key()]=[];self.renderChanged.emit()
    @QtCore.Slot(str)
    def setTarget(self,ident):
        if any(p['id']==ident for p in self.bridge._points):self.target=ident;self.changed.emit();self.renderChanged.emit()
    @QtCore.Slot()
    def clearTarget(self):self.target='';self.changed.emit();self.renderChanged.emit()
    @QtCore.Slot()
    def focusTarget(self):
        target=self.navigation
        if target:self.bridge.pointFocusRequested.emit(target['mx'],target['my'])
    @QtCore.Slot(float,float)
    def requestMarker(self,mx,my):
        x,z=self.bridge.team.world(mx,my);self.editRequested.emit(dict(id='',name='',note='',x=x,z=z,y=self.bridge.raw['y'] if self.bridge.raw else 0,floor=self.bridge.data['floorId']))
    @QtCore.Slot(str)
    def editMarker(self,ident):
        point=next((p for p in self.records.get(self.key(),[]) if p['id']==ident),None)
        if point:self.editRequested.emit(point)
    @QtCore.Slot('QVariantMap',str,str)
    def saveMarker(self,point,name,note):
        try:
            if not name.strip():raise ValueError('请输入标记名称')
            record=copy.deepcopy(self.records);items=record.setdefault(self.key(),[]);ident=point.get('id') or 'personal-'+uuid.uuid4().hex;clean=dict(point,id=ident,name=name.strip(),note=note,kind='自定义');items[:]=[p for p in items if p['id']!=ident]+[clean];self.save(record);self.message='个人标记已保存'
        except Exception as e:self.message='标记未保存：'+str(e)
        self.changed.emit()
    @QtCore.Slot(str)
    def deleteMarker(self,ident):
        try:r=copy.deepcopy(self.records);r[self.key()]=[p for p in r.get(self.key(),[]) if p['id']!=ident];self.save(r);self.message='标记已删除'
        except Exception as e:self.message=str(e)
        self.changed.emit()
    def local_path(self,value):
        url=QtCore.QUrl(value)
        if not url.isLocalFile():raise ValueError('请选择本机JSON文件')
        return Path(url.toLocalFile())
    @QtCore.Slot(str)
    def exportPlans(self,value):
        try:
            path=self.local_path(value).resolve();protected=[self.path,self.bridge.team.path,self.bridge.config_path,self.bridge.config_path.parent/'task_journal/progress.json']
            if path in [p.resolve() for p in protected]:raise ValueError('不能用导出文件覆盖内部配置或进度文件')
            atomic_json(path,dict(schema=1,kind='TarkovQtPlans',personal=dict(schema=1,records=self.records),planning=self.bridge.team.records));self.message='个人标记、路线与手绘已导出（不含任务进度或房间口令）'
        except Exception as e:self.message='未导出：'+str(e)
        self.changed.emit()
    def readImport(self,value):
        path=self.local_path(value)
        if path.stat().st_size>20_000_000:raise ValueError('文件超过20MB')
        value=json.loads(path.read_text(encoding='utf8'))
        if value.get('schema')!=1 or value.get('kind')!='TarkovQtPlans':raise ValueError('不是本程序Qt规划文件')
        personal=self.validate(value['personal']);planning={}
        for key,board in value['planning'].items():
            mode,mapkey=key.split('/',1)
            if mode not in ('pve','pvp') or mapkey not in {m['key'] for m in self.bridge.meta}:raise ValueError('规划地图不正确')
            clean=board_data(board)
            if clean['map']!=mapkey:raise ValueError('规划地图不匹配')
            planning[key]=clean
        count=sum(len(ps) for ps in personal.values());return (personal,planning,f'标记 {count} 个 / 规划地图 {len(planning)} 组。按编号合并，保留未冲突的已有内容。')
    def finishImport(self,result,error):
        if self.closed:return
        self.import_busy=False;self.imported=result
        self.message='无法预览：'+error if error else '导入预览就绪，尚未写入'
        self.changed.emit()
    @QtCore.Slot(str)
    def previewImport(self,value):
        if self.import_busy:return
        self.imported=None;self.last_scope=self.key()
        try:self.finishImport(self.readImport(value),'')
        except Exception as e:self.finishImport(None,str(e))
    @QtCore.Slot(str)
    def previewImportAsync(self,value):
        if self.import_busy:return
        self.imported=None;self.import_busy=True;self.message='正在读取并校验规划文件，尚未写入';self.changed.emit()
        def run():
            result=None;error=''
            try:result=self.readImport(value)
            except Exception as e:error=str(e)
            if not self.closed:self.importFinished.emit(result,error)
        threading.Thread(target=run,daemon=True,name='plan-import-preview').start()
    def close(self):self.closed=True
    @QtCore.Slot()
    def applyImport(self):
        if not self.imported:return
        try:
            if self.error or self.bridge.team.load_error:raise ValueError('本地文件异常，保留原数据')
            personal,planning,_=self.imported;r=copy.deepcopy(self.records);p=copy.deepcopy(self.bridge.team.records)
            for key,items in personal.items():r[key]=list({v['id']:v for v in r.get(key,[])+items}.values())
            for key,b in planning.items():
                prior=p.get(key,dict(map=b['map'],route=[],strokes=[]));route=prior['route']+[v for v in b['route'] if v not in prior['route']];strokes=list({v['id']:v for v in prior['strokes']+b['strokes']}.values());p[key]=board_data(dict(map=b['map'],route=route,strokes=strokes))
            r=self.validate(dict(schema=1,records=r));backup=self.bridge.config_path.parent/('imports/backup-'+str(time.time_ns())+'.json');atomic_json(backup,dict(personal=self.records,planning=self.bridge.team.records));oldr=copy.deepcopy(self.records);oldp=copy.deepcopy(self.bridge.team.records)
            try:atomic_json(self.bridge.team.path,dict(schema=1,records=p));self.save(r)
            except Exception:atomic_json(self.bridge.team.path,dict(schema=1,records=oldp));atomic_json(self.path,dict(schema=1,records=oldr));raise
            self.bridge.team.records=p;self.bridge.team.refresh_plans();self.imported=None;self.message='已合并导入，原数据已备份'
        except Exception as e:self.message='导入未完成：'+str(e)
        self.changed.emit()

    @QtCore.Property('QVariantMap',notify=changed)
    def brushPreferences(self):
        presets=['#ffcf66','#6edbff','#ff8fbc','#78e6a5','#ffffff']
        color=self.bridge.config.get('brush_color',presets[0]);color=color if isinstance(color,str) and re.fullmatch(r'#[a-fA-F0-9]{6}',color) else presets[0]
        stored=self.bridge.config.get('brush_recent',[]);stored=stored if isinstance(stored,list) else []
        try:width=int(self.bridge.config.get('brush_width',3))
        except (ValueError,TypeError,OverflowError):width=3
        recent=[v for v in stored if isinstance(v,str) and re.fullmatch(r'#[a-fA-F0-9]{6}',v) and v not in presets][:6]
        return dict(color=color,width=max(1,min(8,width)),presets=presets,recent=recent)
    @QtCore.Slot(str)
    def setBrushColor(self,value):
        if not re.fullmatch(r'#[a-fA-F0-9]{6}',value):self.message='请输入六位颜色值，例如 #FFCF66';self.changed.emit();return
        color=value.lower();recent=[v for v in self.brushPreferences['recent'] if v!=color]
        if color not in self.brushPreferences['presets']:recent.insert(0,color)
        self.bridge.config.update(brush_color=color,brush_recent=recent[:6]);self.bridge.save();self.changed.emit()
    @QtCore.Slot(int)
    def setBrushWidth(self,value):
        self.bridge.config['brush_width']=max(1,min(8,value));self.bridge.save();self.changed.emit()
    @QtCore.Property('QVariantMap',notify=changed)
    def viewPreferences(self):return dict(sidebarCollapsed=self.bridge.config.get('sidebarCollapsed',False),iconSize=max(12,min(48,self.bridge.config.get('iconSize',30))),playerSize=self.bridge.config.get('playerSize',15),playerOpacity=self.bridge.config.get('playerOpacity',.65),showNames=self.bridge.config.get('showNames',False),keys=[self.bridge.config.get(k,v) for k,v in [('overlay_key','F8'),('passthrough_key','F9'),('marker_key','F10')]])
    @QtCore.Slot(str,float)
    def setDisplay(self,key,value):
        bounds={'iconSize':(12,48),'playerSize':(10,24),'playerOpacity':(.25,1)}
        if key in bounds:self.bridge.config[key]=max(bounds[key][0],min(bounds[key][1],value));self.bridge.save();self.changed.emit()
    @QtCore.Slot(bool)
    def setShowNames(self,value):self.bridge.config['showNames']=value;self.bridge.save();self.changed.emit()
    @QtCore.Slot(str,str,str)
    def setShortcuts(self,a,b,c):
        keys=(a,b,c)
        if any(k not in ['F'+str(i) for i in range(1,13)] for k in keys) or len(set(keys))!=3:self.message='快捷键必须是不同的F1至F12';self.changed.emit();return
        self.bridge.config.update(overlay_key=a,passthrough_key=b,marker_key=c);self.bridge.save();self.message='快捷键已应用';self.changed.emit()
    @QtCore.Slot()
    def markHere(self):
        p=self.bridge.position
        if p.get('valid'):
            x,z=self.bridge.team.world(p['mx'],p['my']);self.saveMarker(dict(x=x,z=z,y=self.bridge.raw['y'],floor=self.bridge.data['floorId']),'标记 '+time.strftime('%H:%M:%S'),'')
        else:self.message='等待有效截图定位后才能标记当前位置';self.changed.emit()

    @QtCore.Slot(float,float,int,result='QVariantMap')
    def constrainHud(self,x,y,size):
        screen=QtGui.QGuiApplication.screenAt(QtCore.QPoint(round(x+size/2),round(y+size/2))) or QtGui.QGuiApplication.primaryScreen();r=screen.availableGeometry();return dict(x=max(r.left(),min(x,r.right()-size)),y=max(r.top(),min(y,r.bottom()-size)))
    @QtCore.Slot(result='QVariantMap')
    def cursorPosition(self):
        p=QtGui.QCursor.pos();return dict(x=p.x(),y=p.y())
    @QtCore.Slot(bool)
    def collapseSidebar(self,value):self.bridge.config['sidebarCollapsed']=value;self.bridge.save();self.changed.emit()
