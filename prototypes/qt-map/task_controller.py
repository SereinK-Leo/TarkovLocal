"""Qt task book using local task metadata, journal and game logs."""
import copy,queue,threading,time
from datetime import datetime,timedelta
from PySide6 import QtCore
from task_catalog import MODE_NAMES,TASK_MODES
from task_journal import TaskJournal,STATES,COLORS,neighborhood
from task_log import TaskLogWatcher,scan_history,CHINA

class TaskBook(QtCore.QObject):
    changed=QtCore.Signal()
    viewChanged=QtCore.Signal()
    scopeChanged=QtCore.Signal()
    progressChanged=QtCore.Signal()
    focusRequested=QtCore.Signal()
    merchantGraphChanged=QtCore.Signal()
    locationChoiceRequested=QtCore.Signal()
    mapCountsChanged=QtCore.Signal()
    def __init__(self,bridge,enabled=True):
        super().__init__(bridge);self.bridge=bridge;self.root=bridge.config_path.parent;self.journal=TaskJournal(self.root)
        self.catalog=bridge.task_library
        self.queue=queue.Queue();self.watcher=TaskLogWatcher(self.root,self.queue) if enabled else None
        self._query='';self._filter='current';self._trader='全部商人';self._map_only=False;self._selected='';self._objective='';self.centre='';self.depth=2;self.graph_trader='';self.graph_status='all';self._merchant_graph={};self._rows=[];self._details={};self._graph={};self._summary='';self._locations=[];self.log_status='未配置日志；首次请校准已接任务';self.error=self.journal.warning or ''
        self._section = 'all'
        self.history=[];self.history_context=None;self.history_busy=False;self.history_cancel=threading.Event();self.preview={};self.history_profiles=[];self.history_rows=[];self.history_progress='尚未扫描历史日志';self.history_token=0
        self.closed=False
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(200)
        if self.watcher and bridge.logFolder:self.select_logs(bridge.logFolder)
        self.refresh()
    @property
    def mode(self):return 'season' if self.bridge.config.get('task_mode')=='season' else self.bridge._mode
    @QtCore.Property(str,notify=viewChanged)
    def modeName(self):return MODE_NAMES[self.mode]
    def objectives(self,ident,mode):
        row=self.catalog['modes'].get(mode,{}).get(ident,{})
        return row.get('objective_ids',{})
    def tasks(self,mode=None):
        mode=mode or self.mode
        result=dict(self.catalog['modes'].get(mode,{}))
        for ident in self.journal.profile['modes'].get(mode,{}):
            if ident not in result:result[ident]=dict(id=ident,name='未收录任务 · '+ident[-6:],trader='未分类',maps=[],objectives=[],requirements=[],requirements_known=False,min_level=0)
        return result
    @QtCore.Property('QVariantList',notify=viewChanged)
    def taskRows(self):return self._rows
    @QtCore.Property(str, notify=viewChanged)
    def taskSection(self):
        return self._section
    @QtCore.Property('QVariantMap',notify=viewChanged)
    def taskDetails(self):return self._details
    @QtCore.Property('QVariantMap',notify=viewChanged)
    def graphData(self):return self._graph
    @QtCore.Property('QVariantMap',notify=merchantGraphChanged)
    def merchantGraphData(self):return self._merchant_graph
    @QtCore.Property('QStringList',notify=viewChanged)
    def merchantTraders(self):return sorted({t['trader'] for t in self.tasks().values()})
    @QtCore.Slot(str,str)
    def setMerchantGraph(self,trader,status):
        if trader not in self.merchantTraders or status not in ('all','unfinished','complete'):return
        self.graph_trader=trader;self.graph_status=status;self.build_merchant_graph(self.tasks())
    def build_merchant_graph(self,tasks):
        from merchant_graph import build
        traders=sorted({t['trader'] for t in tasks.values()})
        if self.graph_trader not in traders:self.graph_trader=traders[0] if traders else ''
        states={i:self.journal.state(self.mode,i)['status'] for i,t in tasks.items() if t['trader']==self.graph_trader}
        graph=build(tasks,self.graph_trader,states,STATES,self.graph_status)
        if graph!=self._merchant_graph:self._merchant_graph=graph;self.merchantGraphChanged.emit()
    @QtCore.Property(str,notify=changed)
    def summary(self):return self._summary
    @QtCore.Property(str,notify=changed)
    def message(self):return self.error
    @QtCore.Property(str,notify=changed)
    def logStatus(self):return self.log_status
    @QtCore.Property(str,notify=changed)
    def dataStatus(self):
        version=self.catalog.get('dataVersion')
        return '已读取本地任务资料 · '+version if version else '尚未导入任务资料包'
    @QtCore.Property('QVariantList',notify=viewChanged)
    def profiles(self):return [dict(id=i,name=p['name']) for i,p in self.journal.data['profiles'].items()]
    @QtCore.Property(str,notify=changed)
    def profileId(self):return self.journal.data['active_profile']
    @QtCore.Property('QStringList',notify=viewChanged)
    def traders(self):return ['全部商人']+sorted({t['trader'] for t in self.tasks().values()})
    @QtCore.Property(bool,notify=changed)
    def onlyActive(self):return self.bridge.config.get('task_only_active',True)
    @QtCore.Property(str,notify=changed)
    def modeHint(self):return self.bridge.config.get('task_log_mode_hint') or 'auto'
    @QtCore.Property('QVariantMap',notify=changed)
    def historyPreview(self):return dict(busy=self.history_busy,status=self.history_progress,profiles=self.history_profiles,rows=self.history_rows,count=len(self.history),ready=self.history_context==(self.mode,self.profileId,self.bridge.logFolder,self.modeHint) and not self.history_busy)
    def point_visible(self,mode,ident):
        entry=self.journal.state(mode,ident)
        override=entry.get('show')
        return bool(override) if override is not None else not self.onlyActive or entry['status']=='active'
    def matches_task_section(self, task):
        if self._section == 'all':
            return True
        return (task.get('kind') == 'story') == (self._section == 'story')
    @QtCore.Slot(str)
    def setTaskSection(self, section):
        if section not in ('all', 'merchant', 'story') or section == self._section:
            return
        self._section = section
        if not self.matches_task_section(self.tasks().get(self._selected, {})):
            self._selected = ''
            self._objective = ''
        self.refresh()
    def refresh(self,progress=False):
        tasks=self.tasks();records=self.journal.profile['modes'][self.mode];counts={s:sum(r['status']==s for r in records.values()) for s in STATES};calibrated=self.journal.profile.get('calibrated',{}).get(self.mode,False)
        self._summary=f"{self.modeName} · {self.journal.profile['name']} · 进行中 {counts['active']} / 待交付 {counts['ready']}"+(' · 首次请校准已接任务' if not calibrated else '')
        current_map=self.bridge.data['key']
        map_ids={ident for ident in tasks if any(loc['map']==current_map for loc in
                 self.bridge.task_locations(ident,'',self.mode))} if self._map_only else set()
        query=self._query.strip().casefold();rows=[]
        for ident,t in sorted(tasks.items(),key=lambda row:(row[1]['trader'],row[1]['name'])):
            if not self.matches_task_section(t):continue
            status=self.journal.state(self.mode,ident)['status']
            if query and query not in (t['name']+' '+ident+' '+t['trader']).casefold():continue
            if self._filter=='current' and status not in ('active','ready'):continue
            if self._filter not in ('current','all') and status!=self._filter:continue
            if self._trader!='全部商人' and t['trader']!=self._trader:continue
            if self._map_only and ident not in map_ids:continue
            rows.append(dict(id=ident,name=t['name'],trader=t['trader'],status=status,statusName=STATES[status],color=COLORS[status],visible=self.journal.visible(self.mode,ident),level=t.get('min_level',0)))
        self._rows=rows
        if self._selected not in tasks:self._selected=rows[0]['id'] if rows else ''
        if self.centre not in tasks:self.centre=self._selected
        self.build_detail(tasks);self.build_graph(tasks);self.build_merchant_graph(tasks);self.viewChanged.emit();self.changed.emit()
        if progress:self.progressChanged.emit()
    def build_detail(self,tasks):
        t=tasks.get(self._selected)
        if not t:self._details={};return
        r=self.journal.state(self.mode,self._selected);req=[]
        for item in t['requirements']:
            req.append(tasks.get(item['task'],{}).get('name',item['task'])+'：'+' / '.join(STATES[s] for s in item['states']))
        failures=[tasks.get(i['task'],{}).get('name',i['task'])+'：'+' / '.join(STATES[s] for s in i['states']) for i in t.get('fail_links',[])]
        self._details=dict(id=self._selected,name=t['name'],trader=t['trader'],status=r['status'],statusName=STATES[r['status']],visible=self.journal.visible(self.mode,self._selected),color=COLORS[r['status']],requirements='\n'.join(req) or ('没有任务前置记录' if t['requirements_known'] else '前置条件未知'),failures='\n'.join(failures),extra='最低等级：'+str(t.get('min_level') or '未提供')+' · 阵营：'+{'all':'不限','Any':'不限','USEC':'USEC','BEAR':'BEAR'}.get(t.get('faction'),t.get('faction') or '未提供')+f"；额外条件 {len(t.get('extra_requirements',[]))} 条、商人条件 {len(t.get('trader_requirements',[]))} 条、额外失败条件 {t.get('extra_failure_conditions',0)} 条",recordSource=r['source'],updated=datetime.fromtimestamp(r['updated'],CHINA).strftime('%Y-%m-%d %H:%M:%S') if r.get('updated') else '未记录')
        goals=self.objectives(self._selected,self.mode)
        covered={goal for row in self.bridge.task_locations(self._selected,'',self.mode) for goal in row['objectiveIds']}
        structured=[dict(id=key,name=row['name'],canLocate=key in covered) for key,row in goals.items()]
        existing={row['name'] for row in structured}
        structured.extend(dict(id='',name=name,canLocate=False) for name in t['objectives'] if name not in existing)
        self._details.update(objectiveRows=structured, focusObjective=self._objective, canLocate=bool(covered),
                             description=t.get('description', ''))
    def refresh_map_links(self):
        if self._map_only:self.refresh()
        elif self._selected:self.build_detail(self.tasks());self.viewChanged.emit()
    def build_graph(self,tasks):
        from merchant_graph import status_style
        levels,edges=neighborhood(tasks,self.centre,self.depth);extra=[]
        for ident in list(levels):
            for r in tasks[ident].get('fail_links',[]):
                if r['task'] in tasks:
                    levels.setdefault(r['task'],levels[ident]-1);extra.append((r['task'],ident,r['states']))
        total=len(levels);ordered=sorted(levels,key=lambda i:(levels[i],tasks[i]['name']));keep=[self.centre]+[i for i in ordered if i!=self.centre];keep=keep[:120];levels={i:levels[i] for i in keep if i in levels};minimum=min(levels.values(),default=0);columns={};nodes=[];positions={}
        for ident in sorted(levels,key=lambda i:(levels[i],tasks[i]['name'])):
            level=levels[ident];row=columns.get(level,0);columns[level]=row+1;x=(level-minimum)*370+24;y=row*96+24;positions[ident]=(x,y);state=self.journal.state(self.mode,ident)['status']
            nodes.append(dict(id=ident,name=tasks[ident]['name'],trader=tasks[ident]['trader'],**status_style(state),x=x,y=y,centre=ident==self.centre))
        lines=[]
        for fail,items in [(False,edges),(True,extra)]:
            for a,b,states in items:
                if a in positions and b in positions:
                    ax,ay=positions[a];bx,by=positions[b];lines.append(dict(x1=ax+240,y1=ay+38,x2=bx,y2=by+38,label=' / '.join(STATES[s] for s in states),failure=fail))
        self._graph=dict(nodes=nodes,edges=lines,width=max((n['x']+270 for n in nodes),default=800),height=max((n['y']+100 for n in nodes),default=500),truncated=total>120,total=total,depth=self.depth)
    def action(self,fn,progress=True):
        try:fn();self.error='';self.refresh(progress)
        except (OSError,ValueError,KeyError,TypeError) as e:self.error='操作未保存：'+str(e);self.changed.emit()
    @QtCore.Slot(str,str,str,bool)
    def setFilter(self,query,status,trader,map_only):
        self._query=query;self._filter=status;self._trader=trader;self._map_only=map_only;self.refresh()
    @QtCore.Slot(str)
    def selectTask(self,ident):
        self.select_objective(ident,'')
    def select_objective(self,ident,objective):
        tasks=self.tasks()
        if ident not in tasks:return False
        self._selected=ident;self._objective=objective;self.error=''
        self.build_detail(tasks);self.viewChanged.emit();self.changed.emit()
        return True
    @QtCore.Slot(str)
    def focusTask(self,ident):
        if ident in self.tasks():self.centre=ident;self._selected=ident;self._objective='';self.refresh();self.focusRequested.emit()
    @QtCore.Slot(int)
    def setDepth(self,value):self.depth=max(1,min(4,value));self.refresh();self.focusRequested.emit()
    @QtCore.Slot('QVariantList',str)
    def setStatus(self,ids,status):
        if ids:
            self.action(lambda:self.journal.manual(self.mode,list(ids),status=status))
            if not self.error and status=='active':self.reveal_layers(ids)
    @QtCore.Slot('QVariantList',int)
    def setVisibility(self,ids,value):
        if not ids:return
        def apply():
            if any(i not in self.tasks() for i in ids):raise ValueError('任务不在当前模式资料中')
            before=copy.deepcopy(self.journal.data);now=time.time()
            for ident in ids:
                record=copy.deepcopy(self.journal.state(self.mode,ident));record.update(show=None if value<0 else bool(value),manual_after=now,updated=now,source='手动校正');self.journal.profile['modes'][self.mode][ident]=record
            self.journal.commit(before)
        self.action(apply)
        if not self.error and value==1:self.reveal_layers(ids)
    def reveal_layers(self,ids):
        self.bridge.reveal_task_categories(ids,self.mode)
    def ready_points(self):
        ids={i for i,r in self.journal.profile['modes'][self.mode].items() if r['status']=='ready'}
        return self.bridge.task_ready_points(ids,self.mode)
    def set_ready_visibility(self,value):
        ids={ident for group in self.ready_points().values() for ident in group}
        if ids:self.setVisibility(sorted(ids),value)
    @QtCore.Slot()
    def showReady(self):self.set_ready_visibility(1)
    @QtCore.Slot(bool)
    def setOnlyActive(self,value):self.bridge.config['task_only_active']=value;self.bridge.save();self.refresh(True)
    @QtCore.Slot(str)
    def newProfile(self,name):self.action(lambda:self.journal.new_profile(name));self.invalidate_scope()
    @QtCore.Slot(str)
    def switchProfile(self,ident):
        if ident!=self.profileId:self.action(lambda:self.journal.switch_profile(ident));self.invalidate_scope()
    def invalidate_scope(self):
        self._locations=[];self.history_context=None;self.history=[];self.history_profiles=[];self.history_rows=[];self.history_progress='档案或模式已切换，请重新扫描历史';self._selected='';self._objective='';self.centre='';self._query='';self._filter='current';self._trader='全部商人';self._map_only=False;self.refresh(True);self.scopeChanged.emit();self.focusRequested.emit()
    @QtCore.Slot()
    def undo(self):self.action(self.journal.undo);self.invalidate_scope()
    @QtCore.Property('QVariantList',notify=changed)
    def locations(self):return self._locations
    @QtCore.Property('QVariantMap',notify=mapCountsChanged)
    def readyCounts(self):
        points=self.ready_points()
        shown={p['id'] for p in self.bridge.pointsData}
        return dict(total=len(points),shown=sum(ident in shown and any(self.point_visible(self.mode,task) for task in tasks)
                                               for ident,tasks in points.items()))
    @QtCore.Slot('QVariantList')
    def calibrate(self,ids):self.setStatus([i for i in ids if self.journal.state(self.mode,i)['status']!='ready'],'active')
    @QtCore.Slot()
    def hideReady(self):self.set_ready_visibility(0)
    @QtCore.Slot(str)
    def locateTask(self,ident):
        self.locateObjective(ident,'')
    @QtCore.Slot(str,str)
    def locateObjective(self,ident,goal):
        if ident not in self.tasks():return
        self.location_context=(self.mode,self.profileId,self.bridge.task_package_identity())
        self._locations=self.bridge.task_locations(ident,goal,self.mode)
        self.error='' if self._locations else '当前地图包在此模式下没有对应点位'
        self.changed.emit()
        if not self._locations:return
        elif len(self._locations)==1:self.chooseLocation(0)
        else:self.locationChoiceRequested.emit()
    @QtCore.Slot(int)
    def chooseLocation(self,index):
        if not 0<=index<len(self._locations) or getattr(self,'location_context',None)!=(
                self.mode,self.profileId,self.bridge.task_package_identity()):return
        self.error='' if self.bridge.locate_task_point(self._locations[index]) else '点位超出当前底图可显示范围'
        self.changed.emit()
    def select_logs(self,folder):
        self.history_context=None
        if self.watcher:self.watcher.select(folder,None if self.modeHint=='auto' else self.modeHint)
        self.log_status='正在监听新增任务事件；历史需要先扫描预览';self.changed.emit()
    @QtCore.Slot(str)
    def setModeHint(self,value):
        if value not in ('auto',*TASK_MODES):return
        self.bridge.config['task_log_mode_hint']=None if value=='auto' else value;self.bridge.save();self.select_logs(self.bridge.logFolder)
    @QtCore.Slot(str)
    def scanHistory(self,date):
        if self.history_busy:return
        try:
            since=datetime.strptime(date,'%Y-%m-%d').replace(tzinfo=CHINA).timestamp()
            if not self.bridge.logFolder:raise ValueError('请先选择日志目录')
        except ValueError as e:self.history_progress='无法扫描：'+str(e);self.changed.emit();return
        self.history_token+=1;token=self.history_token;context=(self.mode,self.profileId,self.bridge.logFolder,self.modeHint);self.history_busy=True;self._locations=[];self.history_context=None;self.history=[];self.history_rows=[];self.history_profiles=[];self.history_cancel.clear();self.history_progress='正在扫描，不修改任务进度';self.changed.emit()
        def worker():
            try:self.queue.put(('history',token,(context,scan_history(context[2],since,None if context[3]=='auto' else context[3],self.history_cancel.is_set,lambda v:self.queue.put(('history_status',token,v))))))
            except Exception as e:self.queue.put(('history_error',token,str(e)))
        threading.Thread(target=worker,daemon=True,name='Qt task history scan').start()
    @QtCore.Slot()
    def cancelHistory(self):self.history_cancel.set();self.history_progress='正在取消扫描，已有进度保持不变';self.changed.emit()
    @QtCore.Slot(str)
    def importHistory(self,profile):
        if self.history_busy or self.history_context!=(self.mode,self.profileId,self.bridge.logFolder,self.modeHint):self.error='预览已失效，请重新扫描';self.changed.emit();return
        events=[e for e in self.history if e.get('mode')==self.mode and (e.get('profile') or '')==profile]
        if not events:self.error='该模式/日志角色没有可导入事件';self.changed.emit();return
        def apply():
            result=self.journal.apply_events(events);self.log_status=f"历史导入：更新 {result['changed']} / 保留旧或手动状态 {result['skipped']} / 角色不匹配 {result['profile_conflicts']}"
        self.action(apply)
    def poll(self):
        if self.closed:return
        status_changed=False
        while not self.queue.empty():
            kind,generation,value=self.queue.get_nowait()
            if kind=='task_log_status' and self.watcher and generation==self.watcher.generation:self.log_status=value;status_changed=True
            elif kind=='task_log_events' and self.watcher and generation==self.watcher.generation:
                try:
                    result=self.journal.apply_events(value);self.watcher.ack([e['key'] for e in value if e.get('mode') in TASK_MODES]);self.log_status=f"任务同步：更新 {result['changed']} / 跳过旧或不完整事件 {result['skipped']} / 角色冲突 {result['profile_conflicts']}";self.refresh(bool(result['changed']))
                except (OSError,ValueError) as e:self.error=str(e);self.watcher.retry([e['key'] for e in value]);self.changed.emit()
            elif kind=='history_status' and generation==self.history_token:self.history_progress=value;status_changed=True
            elif kind=='history_error' and generation==self.history_token:self.history_busy=False;self.history_progress='历史未导入：'+value;self.changed.emit()
            elif kind=='history' and generation==self.history_token:
                self.history_busy=False;context,events=value
                if context!=(self.mode,self.profileId,self.bridge.logFolder,self.modeHint) or self.history_cancel.is_set():self.history_progress='扫描上下文已变化或已取消，请重新扫描'
                else:
                    self.history=events;self.history_context=context;self.history_profiles=[dict(id=p,name=p or '无角色信息') for p in sorted({e.get('profile') or '' for e in events if e.get('mode')==self.mode})];tasks=self.tasks();self.history_rows=[datetime.fromtimestamp(e['time'],CHINA).strftime('%Y-%m-%d %H:%M:%S')+' · '+str(e.get('mode') or '模式未知')+' · '+str(e.get('profile') or '角色未知')[-8:]+' · '+tasks.get(e['task'],{}).get('name',e['task'])+' · '+STATES[e['status']] for e in events[-150:]];self.history_progress=f'可解析事件 {len(events)} 条；仅预览，尚未导入（列表显示最近150条）'
                self.changed.emit()
        if status_changed:self.changed.emit()
    @staticmethod
    def requirement_text(requirements,tasks):
        return '；'.join(tasks.get(r['task'],{}).get('name',r['task'])+'（'+' / '.join(STATES[s] for s in r['states'])+'）' for r in requirements) or '无任务前置记录'
    def close(self):
        self.closed=True;self.timer.stop();self.history_cancel.set()
        if self.watcher:self.watcher.close()
