"""Qt FRP room and portable world-coordinate plans. No game or legacy UI access."""
import copy,json,math,threading,time,uuid
from PySide6 import QtCore,QtGui
from task_catalog import atomic_json
from team_net import RelayRoom,RoomClient,RoomError,PORT,PALETTE,nickname,split_address,check_key,make_invite,parse_invite
from plan_data import board_data,strokes_data,MAX_ROUTE
from freehand import compact_points,smooth_points

class TeamController(QtCore.QObject):
    changed=QtCore.Signal()
    renderChanged=QtCore.Signal()
    planChanged=QtCore.Signal()
    clearOccurred=QtCore.Signal()
    def __init__(self,bridge):
        super().__init__(bridge);self.bridge=bridge;self.client=None;self.room=None;self._status='联机未连接';self.connection_error='';self._indicator_signature=None;self._indicator_time=time.time();self.notice='';self.notice_serial=0;self.error='';self._members=[];self._peers=[];self._plans=[];self._plan_signature=None;self._version=None;self.last_state=object();self.last_board=object();self.path=bridge.config_path.parent/'planning.json';self.records={};self.undo={};self.load_error='';self._tool='pan';self._share=bridge.config.get('share_plans',True)
        try:
            value=json.loads(self.path.read_text(encoding='utf8'))
            if value.get('schema')!=1:raise ValueError('规划版本不正确')
            for key,record in value['records'].items():
                mode,mapkey=key.split('/',1)
                if mode not in ('pve','pvp') or not mapkey:raise ValueError('规划地图不正确')
                clean=board_data(record)
                if clean['map']!=mapkey:raise ValueError('规划地图不一致')
                self.records[key]=clean
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:self.load_error='规划读取失败，原文件保留，禁止覆盖：'+str(e);self.error=self.load_error
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(200);self.refresh_plans()
    @QtCore.Property(bool,notify=changed)
    def active(self):return self.client is not None
    @QtCore.Property(bool,notify=changed)
    def hosting(self):return self.room is not None
    @QtCore.Property(bool,notify=changed)
    def connected(self):return bool(self.client and self.client.view()['connected'])
    @QtCore.Property('QVariantMap',notify=changed)
    def connectionIndicator(self):
        from team_status import indicator
        value=indicator(self.client.view() if self.client else None,self.hosting,self.address,self.localEndpoint,self.connection_error,bool(self.client and self.client.terminal_error))
        signature=(value['code'],value['label'],value['detail'])
        if signature!=self._indicator_signature:self._indicator_signature=signature;self._indicator_time=time.time()
        value['detail']+='\n最近状态变化：'+time.strftime('%H:%M:%S',time.localtime(self._indicator_time))
        return value
    @QtCore.Property(str,notify=changed)
    def status(self):return self._status
    @QtCore.Property(str,notify=changed)
    def message(self):return self.error or self.notice
    @QtCore.Property(bool,notify=changed)
    def hasError(self):return bool(self.error)
    @QtCore.Property(int,notify=changed)
    def feedbackSerial(self):return self.notice_serial
    @QtCore.Property(str,notify=changed)
    def localEndpoint(self):return f'127.0.0.1:{self.room.port}' if self.room else ''
    @QtCore.Property(str,notify=changed)
    def nickname(self):return self.client.view()['name'] if self.client else self.bridge.config.get('team_nickname','队员')
    @QtCore.Property(str,notify=changed)
    def address(self):return self.bridge.config.get('team_address','')
    @QtCore.Property(int,notify=changed)
    def localPort(self):return self.bridge.config.get('team_port',PORT)
    @QtCore.Property('QStringList',constant=True)
    def colors(self):return list(PALETTE)
    @QtCore.Property('QVariantList',notify=changed)
    def members(self):return self._members
    @QtCore.Property('QVariantList',notify=renderChanged)
    def peers(self):return self._peers
    @QtCore.Property('QVariantList',notify=planChanged)
    def plans(self):return self._plans
    @QtCore.Property(bool,notify=changed)
    def canUndo(self):return bool(self.undo.get((self.scope(),self.bridge.data['floorId']),[]))
    @QtCore.Property(str,notify=changed)
    def tool(self):return self._tool
    @QtCore.Property(bool,notify=changed)
    def sharePlans(self):return self._share
    def scope(self):return self.bridge._mode+'/'+self.bridge.data['key']
    def record(self):return copy.deepcopy(self.records.get(self.scope(),dict(map=self.bridge.data['key'],route=[],strokes=[])))
    def save_record(self,record,remember=False):
        if self.load_error:raise ValueError(self.load_error)
        clean=board_data(record);key=self.scope()
        if remember:
            stack=self.undo.setdefault((key,self.bridge.data['floorId']),[]);stack.append(self.record());del stack[:-20]
        updated=copy.deepcopy(self.records);updated[key]=clean
        if self.path.exists():self.path.with_name('planning.previous.json').write_bytes(self.path.read_bytes())
        atomic_json(self.path,dict(schema=1,records=updated));self.records=updated;self.refresh_plans()
    def action(self,fn,connection=False):
        self.notice_serial+=1
        try:
            fn();self.error=''
            if connection:self.connection_error=''
        except (OSError,ValueError,RoomError,TypeError) as e:
            self.error=str(e)
            if connection:self.connection_error=str(e)
        self.changed.emit()
    @QtCore.Slot(str,int,str,str)
    def host(self,name,port,address,color):
        def apply():
            if self.active:raise RoomError('请先离开当前房间')
            clean_name=nickname(name)
            if not 0<=port<=65535:raise RoomError('本地端口不正确')
            if address.strip():split_address(address.strip())
            room=RelayRoom(port=port,mode=self.bridge._mode).start()
            try:client=RoomClient(f'127.0.0.1:{room.port}',room.key,clean_name,color if color in PALETTE else PALETTE[0],mode=self.bridge._mode).start()
            except Exception:room.close();raise
            self.room=room;self.client=client;self.last_state=object();self.last_board=object();self.bridge.config.update(team_nickname=clean_name,team_port=room.port,team_address=address.strip());self.bridge.save();self._status='房间已创建，正在连接本机服务'
        self.action(apply,connection=True)
    @QtCore.Slot(str,str,str,str)
    def join(self,name,address,key,color):
        def apply():
            if self.active:raise RoomError('请先离开当前房间')
            if address.strip().startswith('tarkov-team:'):endpoint,password=parse_invite(address.strip())
            else:endpoint,password=address.strip(),key.strip()
            split_address(endpoint);check_key(password);name_value=nickname(name)
            self.client=RoomClient(endpoint,password,name_value,color if color in PALETTE else PALETTE[0],mode=self.bridge._mode).start();self.last_state=object();self.last_board=object();self.bridge.config.update(team_nickname=name_value,team_address=endpoint);self.bridge.save();self._status='正在加入房间'
        self.action(apply,connection=True)
    @QtCore.Slot(str)
    def rename(self,name):
        def apply():
            clean=nickname(name)
            if self.client:self.client.rename(clean)
            self.bridge.config['team_nickname']=clean;self.bridge.save();self.notice='昵称已应用'
        self.action(apply)
    @QtCore.Slot(str)
    def copyInvite(self,address):
        def apply():
            if not self.client:raise RoomError('请先创建或加入房间')
            invite=make_invite(address.strip(),self.client.key);QtGui.QGuiApplication.clipboard().setText(invite);self.bridge.config['team_address']=address.strip();self.bridge.save();self.notice='邀请已复制，可粘贴发给队友（包含房间口令）'
        self.action(apply)
    @QtCore.Slot(result='QVariantMap')
    def pasteInvite(self):
        try:
            address,key=parse_invite(QtGui.QGuiApplication.clipboard().text());self.error='';return dict(address=address,key=key)
        except RoomError as e:self.error=str(e);self.changed.emit();return {}
    @QtCore.Slot()
    def leave(self):
        client,room=self.client,self.room;self.client=None;self.room=None;self._members=[];self._peers=[];self._status='已离开房间';self.connection_error='';self._version=None;self.error='';self.renderChanged.emit();self.refresh_plans();self.changed.emit()
        def close():
            if client:client.close()
            if room:room.close()
        threading.Thread(target=close,daemon=True,name='Qt room shutdown').start()
    @QtCore.Slot(str)
    def setTool(self,tool):
        if tool in ('pan','route','paint'):self._tool=tool;self.bridge.clearDetails();self.changed.emit()
    @QtCore.Slot(bool)
    def setSharePlans(self,value):self._share=value;self.bridge.config['share_plans']=value;self.bridge.save();self.changed.emit();self.refresh_plans()
    def world(self,mx,my):
        a,b=self.bridge.data['bounds'];return [a[0]+mx/self.bridge.data['width']*(b[0]-a[0]),a[1]+my/self.bridge.data['height']*(b[1]-a[1])]
    @QtCore.Slot(float,float)
    def addRoute(self,mx,my):
        def apply():
            record=self.record()
            if len(record['route'])>=MAX_ROUTE:raise ValueError('路线最多256个节点')
            record['route'].append(self.world(mx,my)+[self.bridge.data['floorId']]);self.save_record(record,True)
        self.action(apply)
    @QtCore.Slot('QVariantList',str,int)
    def addStroke(self,points,color,width):
        def apply():
            if len(points)<2:return
            screen=[[p.get('sx',p['x']),p.get('sy',p['y'])] for p in points];world=[self.world(p['x'],p['y']) for p in points];world=compact_points(world,screen)
            stroke=dict(id=uuid.uuid4().hex,color=color,width=width,floor=self.bridge.data['floorId'],points=world);record=self.record();record['strokes']=strokes_data(record['strokes']+[stroke]);self.save_record(record,True)
        self.action(apply)
    @QtCore.Slot()
    def undoPlan(self):
        def apply():
            key=(self.scope(),self.bridge.data['floorId']);stack=self.undo.get(key,[])
            if not stack:return
            previous=stack[-1];current=self.record();floor=self.bridge.data['floorId']
            if [p for p in current['route'] if p[2]==floor]!=[p for p in previous['route'] if p[2]==floor]:
                if [p for p in current['route'] if p[2]!=floor]!=[p for p in previous['route'] if p[2]!=floor]:raise ValueError('其他楼层路线已更改，无法撤销此路线操作')
                current['route']=previous['route']
            current['strokes']=[s for s in current['strokes'] if s['floor']!=floor]+[s for s in previous['strokes'] if s['floor']==floor];self.save_record(current);stack.pop()
        self.action(apply)
    @QtCore.Slot(str)
    def clearLocal(self,what):
        def apply():
            record=self.record();floor=self.bridge.data['floorId']
            if what=='route':record['route']=[p for p in record['route'] if p[2]!=floor]
            elif what=='paint':record['strokes']=[s for s in record['strokes'] if s['floor']!=floor]
            else:raise ValueError('清除类型不正确')
            self.save_record(record,True);self.clearOccurred.emit()
        self.action(apply)
    @QtCore.Slot()
    def clearRoomPaint(self):
        def apply():
            if not self.room:raise RoomError('只有房主可以清除全队手绘')
            self.room.clear_drawings(self.bridge.data['key'],self.bridge.data['floorId'])
        self.action(apply)
    def refresh_plans(self):
        data=self.bridge.data;a,b=data['bounds'];floor=data['floorId']
        remote=self.client.board_view() if self.client and self.client.view()['connected'] else []
        signature=(self.scope(),floor,data['width'],data['height'],data['bounds'],self.record(),remote,self.client.view()['self_id'] if self.client else None)
        if signature==self._plan_signature:return
        self._plan_signature=signature
        def project(x,z):return dict(x=(x-a[0])/(b[0]-a[0])*data['width'],y=(z-a[1])/(b[1]-a[1])*data['height'])
        layers=[dict(owner='local',name='我',color='#ffcf66',board=self.record())]
        if self.client and self.client.view()['connected']:
            layers += [entry for entry in remote if entry['owner']!=self.client.view()['self_id'] and entry.get('board') and entry['board']['map']==data['key']]
        plans=[]
        for layer in layers:
            board=layer['board'];nodes=[];segments=[];strokes=[]
            for index,p in enumerate(board['route']):
                if p[2]!=floor:continue
                point=project(*p[:2]);nodes.append(dict(point,index=index+1))
                if index and board['route'][index-1][2]==floor:segments.append(dict(a=project(*board['route'][index-1][:2]),b=point))
            for stroke in board['strokes']:
                if stroke['floor']==floor:strokes.append(dict(color=stroke['color'],width=stroke['width'],points=[project(x,z) for x,z in smooth_points(stroke['points'],2)]))
            plans.append(dict(owner=layer['owner'],name=layer['name'],color=layer['color'],nodes=nodes,segments=segments,strokes=strokes))
        if self._plans!=plans:self._plans=plans;self.planChanged.emit()
    def scope_changed(self):self.last_state=object();self.last_board=object();self.refresh_plans();self.refresh_peers();self.changed.emit()
    def refresh_peers(self):
        peers=[];members=[];data=self.bridge.data;a,b=data['bounds'];w,h=data['width'],data['height']
        meta=self.bridge._package.maps if self.bridge._package else {}
        view=self.client.view() if self.client else dict(members=[],self_id=None,connected=False)
        for member in view['members'] if view['connected'] else []:
            state=member.get('state');mine=member['id']==view['self_id'];age=int(state['age']) if state else -1;mapkey=state['map'] if state else '';mapmeta=meta.get(mapkey,{});floor=next((f['name'] for f in mapmeta.get('floors',[]) if f['id']==state['floor']),'未知楼层') if state else ''
            members.append(dict(id=member['id'],name=member['name']+('（我）' if mine else ''),color=member['color'],location=(mapmeta.get('name',mapkey)+' / '+floor) if state else '等待截图',age=f'{age}秒前'+(' · 已过期' if age>30 else '') if state else '尚未定位'))
            if mine or not state or mapkey!=data['key']:continue
            x,y,z,qw=state['q'];dx=2*(x*z+qw*y)*w/(b[0]-a[0]);dy=(1-2*(x*x+y*y))*h/(b[1]-a[1]);angle=math.degrees(math.atan2(dy,dx))-90
            ranks={f['id']:f['order'] for f in mapmeta.get('floors',[])};relation=ranks.get(state['floor'],0)-ranks.get(data['floorId'],0)
            peers.append(dict(relation=relation,id=member['id'],name=member['name'],color=member['color'],mx=(state['x']-a[0])/(b[0]-a[0])*w,my=(state['z']-a[1])/(b[1]-a[1])*h,angle=angle,stale=age>30,floor=floor,sameFloor=state['floor']==data['floorId'],age=age))
        self._members=members
        if self._peers!=peers:self._peers=peers;self.renderChanged.emit()
    def poll(self):
        if not self.client:return
        view=self.client.view();raw=self.bridge.raw;state=dict(x=raw['x'],y=raw['y'],z=raw['z'],q=raw['q'],map=self.bridge.data['key'],floor=self.bridge.data['floorId'],age=max(0,time.time()-raw['stamp'])) if raw and raw['map']==self.bridge.data['key'] and time.time()-raw['stamp']<2591940 else None
        signature=(raw['stamp'],raw['x'],raw['y'],raw['z'],tuple(raw['q']),state['map'],state['floor']) if state else None
        if signature!=self.last_state:self.client.set_state(state);self.last_state=signature
        try:
            for event in self.client.pending_board_clears():
                if self.load_error:raise ValueError(self.load_error)
                key=self.bridge._mode+'/'+event['map'];updated=copy.deepcopy(self.records);record=updated.get(key)
                if record:record['strokes']=[s for s in record['strokes'] if event['floor'] is not None and s['floor']!=event['floor']]
                atomic_json(self.path,dict(schema=1,records=updated));self.records=updated;self.undo={};self.clearOccurred.emit();self.client.set_board(self.record() if self._share else None);self.client.ack_board_clears(event['epoch']);self.refresh_plans()
            board=self.record() if self._share else None;self.client.set_board(board)
        except (ValueError,OSError) as e:self.error='规划未共享：'+str(e)
        self._status=('房主 · ' if self.room else '')+view['status']+(f" · {len(view['members'])}/8 人" if view['connected'] else '')
        if self._version!=view['version']:
            self._version=view['version'];self.refresh_peers();self.refresh_plans();self.changed.emit()
    def close(self):
        self.timer.stop();client,room=self.client,self.room;self.client=None;self.room=None
        if client:client.close()
        if room:room.close()
