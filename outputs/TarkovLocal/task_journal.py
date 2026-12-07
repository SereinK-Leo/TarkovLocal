"""Personal task progression is independent of downloaded task metadata."""
import copy,json,time,uuid,re
from pathlib import Path
from task_catalog import atomic_json,ID,TASK_MODES
STATES={'unknown':'未知','notaccepted':'未接取','active':'进行中','ready':'待交付','complete':'已完成','failed':'失败/取消'}
COLORS={'unknown':'#84887d','notaccepted':'#9a9b8b','active':'#b3d58e','ready':'#dec17e','complete':'#7f9f88','failed':'#ce9382'}

class TaskJournal:
    def __init__(self,folder):
        self.root=Path(folder)/'task_journal';self.warning=None
        initial=dict(schema=1,active_profile='default',profiles={'default':self.empty_profile('默认角色')},seen=[])
        try:
            data=json.loads((self.root/'progress.json').read_text(encoding='utf8'))
            if data.get('schema')!=1 or not data.get('profiles') or data.get('active_profile') not in data['profiles']:raise ValueError('任务进度格式错误')
            for p in data['profiles'].values():
                p['modes'].setdefault('season',{})
                for mode in TASK_MODES:
                    if not isinstance(p['modes'][mode],dict):raise ValueError('任务模式进度错误')
                    for ident,record in p['modes'][mode].items():
                        if not ID.fullmatch(ident) or record.get('status') not in STATES:raise ValueError('任务进度记录错误')
            self.data=data
        except FileNotFoundError:self.data=initial
        except (OSError,ValueError,KeyError,TypeError) as error:self.data=initial;self.warning='原任务进度未覆盖；读取失败：'+str(error)
    @staticmethod
    def empty_profile(name):
        return dict(name=name,bindings={},modes={mode:{} for mode in TASK_MODES},
                    calibrated=dict.fromkeys(TASK_MODES,False))
    @property
    def profile(self):return self.data['profiles'][self.data['active_profile']]
    def state(self,mode,ident):return self.profile['modes'][mode].get(ident,dict(status='unknown',source='未知',updated=0))
    def visible(self,mode,ident):
        if not ident:return False
        record=self.state(mode,ident)
        return record.get('show') if record.get('show') is not None else record['status']=='active'
    def commit(self,before):
        if self.warning:self.data=before;raise ValueError(self.warning+'；请先恢复或另建进度文件')
        backup=self.root/'progress_backups'/(str(time.time_ns())+'-'+uuid.uuid4().hex[:6]+'.json')
        try:
            atomic_json(backup,before);atomic_json(self.root/'progress.json',self.data)
        except Exception:self.data=before;raise
    def manual(self,mode,idents,status=None,show='unchanged',now=None):
        if status is not None and status not in STATES:raise ValueError('任务状态错误')
        if any(not ID.fullmatch(ident) for ident in idents):raise ValueError('任务ID错误')
        before=copy.deepcopy(self.data);now=time.time() if now is None else now
        for ident in idents:
            if not ID.fullmatch(ident):raise ValueError('任务ID错误')
            record=copy.deepcopy(self.state(mode,ident))
            if status is not None:record.update(status=status,manual_after=now,show=None)
            if show!='unchanged':record['show']=show
            record.update(source='手动校正',updated=now);self.profile['modes'][mode][ident]=record
        self.profile.setdefault('calibrated',{})[mode]=True;self.commit(before)
    def apply_events(self,events,now=None):
        before=copy.deepcopy(self.data);changed=0;skipped=0;conflicts=0;seen=set(self.data.get('seen',[]));now=time.time() if now is None else now
        for e in sorted(events,key=lambda e:e.get('time',0)):
            ident=e.get('task');mode=e.get('mode');when=e.get('time');status=e.get('status')
            if mode not in TASK_MODES or not ID.fullmatch(ident or '') or status not in STATES or not isinstance(when,(int,float)) or when<=0 or when>now+300:skipped+=1;continue
            key=self.data['active_profile']+'|'+e['key']
            if key in seen:continue
            bound=self.profile.setdefault('bindings',{}).get(mode);profile=e.get('profile')
            if bound and profile and bound!=profile:conflicts+=1;continue
            record=self.state(mode,ident)
            if when<=max(record.get('event_at',0),record.get('manual_after',0)):skipped+=1;seen.add(key);continue
            if profile and not bound:self.profile['bindings'][mode]=profile
            self.profile['modes'][mode][ident]=dict(status=status,source='游戏日志',updated=now,event_at=when,manual_after=record.get('manual_after',0),show=None)
            seen.add(key);changed+=1
        self.data['seen']=list(sorted(seen))[-10000:]
        if self.data!=before:self.commit(before)
        return dict(changed=changed,skipped=skipped,profile_conflicts=conflicts)
    def new_profile(self,name):
        name=name.strip()[:80]
        if not name:raise ValueError('请输入档案名称')
        if any(p['name']==name for p in self.data['profiles'].values()):raise ValueError('档案名称已存在，请使用不同名称')
        before=copy.deepcopy(self.data);ident=uuid.uuid4().hex;self.data['profiles'][ident]=self.empty_profile(name);self.data['active_profile']=ident;self.commit(before);return ident
    def switch_profile(self,ident):
        if ident not in self.data['profiles']:raise ValueError('档案不存在')
        before=copy.deepcopy(self.data);self.data['active_profile']=ident;self.commit(before)
    def undo(self):
        files=sorted((self.root/'progress_backups').glob('*.json'),reverse=True)
        if not files:raise ValueError('还没有可恢复的进度备份')
        restored=json.loads(files[0].read_text(encoding='utf8'))
        if restored.get('schema')!=1 or restored.get('active_profile') not in restored.get('profiles',{}):raise ValueError('进度备份格式错误')
        for profile in restored['profiles'].values():
            profile['modes'].setdefault('season',{})
        if self.warning and (self.root/'progress.json').exists():
            original=self.root/'unreadable_progress'/str(time.time_ns());original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes((self.root/'progress.json').read_bytes())
        before=self.data;self.data=restored
        try:atomic_json(self.root/'progress.json',restored)
        except Exception:self.data=before;raise
        self.warning=None
        # Record current state separately, leaving the restored historical snapshot intact.
        atomic_json(self.root/'progress_redo'/(str(time.time_ns())+'.json'),before)

def neighborhood(tasks,centre,depth=2):
    if centre not in tasks:return {},[]
    children={}
    for ident,t in tasks.items():
        for r in t['requirements']:children.setdefault(r['task'],set()).add(ident)
    levels={centre:0}
    for direction in (-1,1):
        frontier={centre}
        for step in range(1,depth+1):
            nxt=set()
            for ident in frontier:
                neighbors={r['task'] for r in tasks[ident]['requirements']} if direction<0 else children.get(ident,set())
                for other in neighbors:
                    if other in tasks and other not in levels:levels[other]=direction*step;nxt.add(other)
            frontier=nxt
    edges=[(r['task'],ident,r['states']) for ident in levels for r in tasks[ident]['requirements'] if r['task'] in levels]
    return levels,edges
