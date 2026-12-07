"""Read-only task log parsing and incremental tails. No game process access."""
import codecs,copy,hashlib,json,re,threading,time
from pathlib import Path
from datetime import datetime,timezone,timedelta
from task_catalog import atomic_json,ID
CHINA=timezone(timedelta(hours=8))
HEADER=re.compile(r'(?m)^\d{4}[-.]\d{2}[-.]\d{2}[ T]\d{2}:\d{2}:\d{2}')
STAMP=re.compile(r'^(\d{4}[-.]\d{2}[-.]\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:[+-]\d{2}:?\d{2}|Z)?)')
STATUS={'started':'active','active':'active','availableforfinish':'ready','ready':'ready','success':'complete','finished':'complete','failed':'failed'}
LOG_MODES={'pve':'pve','regular':'pvp','pvp':'pvp','pvpseason':'season','seasonal':'season','szn':'season'}
def parse_time(text):
    m=STAMP.match(text)
    if not m:return None
    value=m[1];value=value[:10].replace('.','-')+value[10:];value=value.replace(',','.').replace('Z','+00:00')
    try:
        d=datetime.fromisoformat(value)
        return (d if d.tzinfo else d.replace(tzinfo=CHINA)).timestamp()
    except ValueError:return None

def session_mode(line):
    if not STAMP.match(line):
        return None
    match=re.search(r'Session mode:\s*([\w-]+)',line,re.I)
    return match[1].lower() if match else None

def context_from(text,context=None):
    ctx=dict(context or {})
    for line in text.splitlines():
        if not STAMP.match(line):continue
        mode=session_mode(line)
        if mode:
            ctx.pop('profile',None)
            ctx['mode']=LOG_MODES.get(mode)
            if parse_time(line):ctx['since']=parse_time(line)
        profile=re.search(r'(?:Select(?:ed)?Profile|PrepareSelectedProfileLocally)\s+ProfileId:([\w-]+)',line)
        if profile:ctx['profile']=profile[1]
    return ctx

def parse_record(text,context=None,mode_hint=None):
    ctx=context_from(text,context);events=[];when=parse_time(text)
    def add(ident,status,at):
        if not ID.fullmatch(str(ident or '')) or not status or not at:return
        mode=ctx.get('mode') or mode_hint;profile=ctx.get('profile')
        if (when or at)<ctx.get('since',0):mode=mode_hint;profile=None
        key=hashlib.sha256(f'{mode}|{profile}|{ident}|{status}|{at}'.encode()).hexdigest()
        events.append(dict(task=ident,status=status,time=at,logged_at=when or at,mode=mode,profile=profile,key=key))
    # Trader notification type numbers are explicit task events, not generic chat text.
    at=text.find('{')
    if at>=0:
        try:
            data,_=json.JSONDecoder().raw_decode(text[at:]);message=data.get('message',{}) if isinstance(data,dict) else {}
            if 'ChatMessageReceived' in text and message.get('type') in (10,11,12):
                ident=str(message.get('templateId','')).split(' ')[0];msg_time=message.get('dt')
                add(ident,{10:'active',11:'failed',12:'complete'}[message['type']],float(msg_time) if isinstance(msg_time,(int,float)) and msg_time>1_000_000_000 else when)
            elif re.search(r'quest|task',text[:at],re.I) and isinstance(data,dict):
                ident=data.get('questId') or data.get('taskId');status=STATUS.get(str(data.get('status','')).lower());add(ident,status,when)
        except (ValueError,TypeError,IndexError):pass
    # Accept only explicit quest status changes, never task names in an error message.
    m=re.search(r'(?:quest|task)\s+([a-f0-9]{24})\s+(?:status\s*(?:changed\s*)?(?:to|:|=)?\s*)?(Started|AvailableForFinish|Success|Finished|Failed)\b',text.split('\n',1)[0] if '{' not in text else '',re.I)
    if m and not re.search(r'error|exception',text[:160],re.I):add(m[1],STATUS[m[2].lower()],when)
    unique={e['key']:e for e in events}
    return list(unique.values()),ctx

class LogParser:
    def __init__(self,context=None,hint=None):self.context=dict(context or {});self.hint=hint;self.buffer=''
    def feed(self,text,final=False):
        self.buffer+=text
        if len(self.buffer)>2_000_000:self.buffer=self.buffer[-2_000_000:]
        starts=[m.start() for m in HEADER.finditer(self.buffer)];events=[]
        if not starts:
            if final:self.buffer=''
            return events
        blocks=[]
        for i in range(len(starts)-1):blocks.append(self.buffer[starts[i]:starts[i+1]])
        tail=self.buffer[starts[-1]:]
        complete=final or ('{' not in tail and tail.endswith('\n'))
        if '{' in tail:
            try:
                _,end=json.JSONDecoder().raw_decode(tail[tail.index('{'):]);end+=tail.index('{');remainder=tail[end:].lstrip('\r\n');tail=tail[:end];complete=True
            except ValueError:pass
        if complete:blocks.append(tail);self.buffer=locals().get('remainder','')
        else:self.buffer=tail
        for block in blocks:
            found,self.context=parse_record(block,self.context,self.hint);events+=found
        return events

def files_in(folder):
    root=Path(folder)
    if (root/'Logs').is_dir():root=root/'Logs'
    if not root.is_dir():return []
    return sorted((p for p in root.rglob('*.log') if any(k in p.name.lower() for k in ('application','notifications','output'))),key=lambda p:(p.stat().st_mtime_ns,str(p)))

class ContextReader:
    def __init__(self):self.offset=0;self.buffer='';self.context={};self.timeline=[];self.identity=None;self.prefix=None;self.mtime=None
    def read(self,path,cancel=lambda:False):
        stat=path.stat();identity=(stat.st_dev,stat.st_ino,getattr(stat,'st_birthtime_ns',0))
        with path.open('rb') as head:prefix=hashlib.sha256(head.read(256)).hexdigest()
        if stat.st_size<self.offset or self.identity not in (None,identity) or (stat.st_size==self.offset and self.mtime!=stat.st_mtime_ns and self.prefix not in (None,prefix)):self.__init__()
        self.identity=identity;self.prefix=prefix;self.mtime=stat.st_mtime_ns
        if stat.st_size>100_000_000:return
        with path.open('rb') as stream:
            stream.seek(self.offset)
            while data:=stream.read(1_000_000):
                if cancel():raise ValueError('日志读取已取消')
                self.offset=stream.tell();lines=(self.buffer+data.decode('utf8',errors='replace')).split('\n');self.buffer=lines.pop()
                for line in lines:
                    if 'Session mode:' not in line and 'ProfileId:' not in line:continue
                    timestamp=parse_time(line)
                    if timestamp:
                        self.context=context_from(line,self.context);self.timeline.append((timestamp,dict(self.context)))
        self.timeline=self.timeline[-10000:]

def resolve_context(events,timeline,hint=None):
    import bisect
    timeline=sorted(timeline,key=lambda p:p[0]);times=[t for t,c in timeline];out=[]
    for event in events:
        e=dict(event);index=bisect.bisect_right(times,e.get('logged_at',e['time']))-1
        if index>=0:
            ctx=timeline[index][1];e['mode']=ctx.get('mode') or hint;e['profile']=ctx.get('profile')
        e['key']=hashlib.sha256(f"{e.get('mode')}|{e.get('profile')}|{e['task']}|{e['status']}|{e['time']}".encode()).hexdigest();out.append(e)
    return out

def scan_history(folder,since,mode_hint=None,cancel=lambda:False,progress=lambda s:None):
    files=files_in(folder);contexts={};events=[];timelines={}
    for path in files:
        if any(k in path.name.lower() for k in ('application','output')):
            reader=ContextReader();reader.read(path,cancel);timelines.setdefault(str(path.parent),[]).extend(reader.timeline)
    for n,p in enumerate(files):
        if cancel():raise ValueError('历史日志扫描已取消')
        progress(f'扫描历史日志 {n+1}/{len(files)}')
        if p.stat().st_size>100_000_000:continue
        ctx=contexts.get(str(p.parent),{})
        # Application mode and identity are session context shared by sibling logs.
        siblings=[f for f in files if f.parent==p.parent and 'application' in f.name.lower()]
        if siblings:
            with siblings[-1].open('rb') as f:f.seek(max(0,siblings[-1].stat().st_size-1_000_000));ctx=context_from(f.read().decode('utf8',errors='replace'),ctx)
        parser=LogParser(ctx,mode_hint)
        with p.open('rb') as f:
            decoder=codecs.getincrementaldecoder('utf8')(errors='replace')
            while data:=f.read(256_000):
                if cancel():raise ValueError('历史日志扫描已取消')
                events+=parser.feed(decoder.decode(data))
        events+=parser.feed('',final=True);contexts[str(p.parent)]=parser.context
        # Resolve this file's events against the session's timestamped mode/profile history.
        local=[e for e in events if '_resolved' not in e];events=[e for e in events if '_resolved' in e]+[dict(e,_resolved=True) for e in resolve_context(local,timelines.get(str(p.parent),[]),mode_hint)]
    events=[e for e in events if e['time']>=since];unique={e['key']:e for e in events}
    return sorted(unique.values(),key=lambda e:e['time'])

class TaskLogWatcher:
    def __init__(self,folder,events):
        self.state_path=Path(folder)/'task_journal'/'log_cursors.json';self.events=events;self.stop=threading.Event();self.lock=threading.Lock();self.folder='';self.generation=0;self.hint=None
        try:self.saved=json.loads(self.state_path.read_text(encoding='utf8'))
        except (OSError,ValueError):self.saved={}
        self.checkpoint=self.saved.pop('_checkpoint',0);self.saved_root=self.saved.pop('_root','');self.started_at=time.time_ns()
        self.pending={e['key']:e for e in self.saved.pop('_pending',[]) if isinstance(e,dict) and 'key' in e};self.announced=set();self.change_serial=0;self.saved_serial=-1
        self.thread=threading.Thread(target=self.run,daemon=True,name='Task journal log reader');self.thread.start()
    def select(self,folder,hint=None):
        with self.lock:self.folder=str(folder);self.hint=hint;self.generation+=1;self.started_at=time.time_ns()
    def ack(self,keys):
        with self.lock:
            for key in keys:self.pending.pop(key,None)
            self.change_serial+=1
    def retry(self,keys):
        with self.lock:self.announced.difference_update(keys)
    def run(self):
        generation=-1;parsers={};offsets={};contexts={};context_readers={};last_save=0;last_message=''
        while not self.stop.wait(1):
            with self.lock:folder=self.folder;current=self.generation;hint=self.hint
            if not folder:continue
            if current!=generation:generation=current;parsers={};offsets={};contexts={};context_readers={};self.announced=set()
            try:
                files=files_in(folder)[-300:];all_events=[];timelines={}
                for path in files:
                    if any(k in path.name.lower() for k in ('application','output')):
                        reader=context_readers.setdefault(str(path),ContextReader());reader.read(path,self.stop.is_set);timelines.setdefault(str(path.parent),[]).extend(reader.timeline)
                for p in files:
                    if self.stop.is_set():return
                    stat=p.stat();key=str(p.resolve());session=str(p.parent);saved=self.saved.get(key,{})
                    identity=f'{stat.st_dev}:{stat.st_ino}:{getattr(stat,"st_birthtime_ns",0)}'
                    if 'application' in p.name.lower():
                        with p.open('rb') as f:f.seek(max(0,stat.st_size-256_000));contexts[session]=context_from(f.read().decode('utf8',errors='replace'),contexts.get(session))
                    if key not in parsers:
                        offset=saved.get('offset') if saved.get('created')==identity and isinstance(saved.get('offset'),int) and 0<=saved['offset']<=stat.st_size else (0 if getattr(stat,'st_birthtime_ns',stat.st_ctime_ns)>=(self.checkpoint if self.saved_root==str(Path(folder).resolve()) and self.checkpoint else self.started_at) else stat.st_size)
                        offsets[key]=offset;parsers[key]=LogParser(contexts.get(session) or saved.get('context'),hint)
                        if offset==saved.get('offset'):parsers[key].buffer=saved.get('buffer','')
                    parser=parsers[key]
                    if contexts.get(session):parser.context.update(contexts[session])
                    with p.open('rb') as head:prefix=hashlib.sha256(head.read(256)).hexdigest()
                    replaced=saved.get('created') not in (None,identity)
                    rewritten=stat.st_size==offsets[key] and saved.get('mtime')!=stat.st_mtime_ns and saved.get('prefix') not in (None,prefix)
                    if stat.st_size<offsets[key] or replaced or rewritten:offsets[key]=0;parser.buffer=''
                    with p.open('rb') as f:f.seek(offsets[key]);data=f.read(512_000);offsets[key]=f.tell()
                    if data:all_events+=resolve_context(parser.feed(data.decode('utf8',errors='replace')),timelines.get(session,[]),hint)
                    self.saved[key]=dict(offset=max(0,offsets[key]-len(parser.buffer.encode('utf8'))),created=identity,context=parser.context,prefix=prefix,mtime=stat.st_mtime_ns)
                with self.lock:
                    for e in all_events:self.pending[e['key']]=e
                    if all_events:self.change_serial+=1
                    outgoing=[]
                    for key,e in list(self.pending.items()):
                        if not e.get('mode') and hint:
                            e=dict(e,mode=hint);e['key']=hashlib.sha256(f"{hint}|{e.get('profile')}|{e['task']}|{e['status']}|{e['time']}".encode()).hexdigest();self.pending.pop(key);self.pending[e['key']]=e;key=e['key']
                        if key not in self.announced:outgoing.append(e)
                # Persist unread-event recovery before handing off to the UI.
                if outgoing or self.saved_serial!=self.change_serial or time.monotonic()-last_save>10:
                    with self.lock:snapshot=copy.deepcopy(self.saved);snapshot['_pending']=list(self.pending.values());snapshot['_checkpoint']=time.time_ns();snapshot['_root']=str(Path(folder).resolve());serial=self.change_serial
                    atomic_json(self.state_path,snapshot);last_save=time.monotonic();self.saved_serial=serial;self.checkpoint=snapshot['_checkpoint'];self.saved_root=snapshot['_root']
                if outgoing:
                    self.events.put(('task_log_events',generation,outgoing))
                    with self.lock:self.announced.update(e['key'] for e in outgoing)
                message=f'实时监听最近 {len(files)} 个日志文件；历史记录请使用扫描导入' if files else '未找到受支持的游戏日志；可选择游戏目录或Logs目录'
                if message!=last_message:self.events.put(('task_log_status',generation,message));last_message=message
            except (OSError,ValueError,TypeError) as error:
                message='任务日志读取异常：'+str(error)[:120]
                if message!=last_message:self.events.put(('task_log_status',generation,message));last_message=message
    def close(self):
        self.stop.set();self.thread.join(timeout=.3)
