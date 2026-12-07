"""Read-only screenshot filename and application-log inputs for the Qt prototype."""
import math,os,re,threading,queue,time
from pathlib import Path
from raid_alerts import RaidStages,line_map,parse_log_map as raid_log_map
from task_log import LOG_MODES,session_mode

NUMBER=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
POSITION=re.compile(r',\s*'.join([f'({NUMBER})']*3)+r'_\s*'+r',\s*'.join([f'({NUMBER})']*4))
ALIASES={'bigmap':'customs','woods':'woods','shoreline':'shoreline','interchange':'interchange','rezervbase':'reserve','lighthouse':'lighthouse','tarkovstreets':'streets-of-tarkov','sandbox':'ground-zero','sandbox_high':'ground-zero','factory4_day':'factory','factory4_night':'factory','terminal':'terminal','laboratory':'the-lab','labyrinth':'the-labyrinth','icebreaker':'icebreaker'}

def parse_filename(name):
    match=POSITION.search(Path(name).name)
    if not match:return None
    values=list(map(float,match.groups()));norm=math.hypot(*values[3:])
    if not all(math.isfinite(n) for n in values) or not math.isfinite(norm) or norm<.001:return None
    return dict(x=values[0],y=values[1],z=values[2],q=[n/norm for n in values[3:]])

def parse_map(text,*,raw=False):
    return raid_log_map(text,ALIASES,raw=raw)

def log_map_event(text,mode):
    event=None
    for line in text.splitlines():
        session=session_mode(line)
        if session:
            mode=LOG_MODES.get(session)
        identifier=line_map(line,ALIASES,raw=True)
        if identifier:event=(identifier,mode)
    return event,mode


def choose_floor(floors,p,map_key=None):
    def contains(extent):
        low,high=extent.get('height',[-1e9,1e9])
        if not low<=p['y']<high:return False
        boxes=extent.get('bounds',[])
        # Woods terrain overlaps the legacy basement altitude range. Without
        # a surveyed horizontal footprint, height alone cannot identify a bunker.
        # Apply at selection time so downloaded/old snapshots are safe too.
        if map_key=='woods' and not boxes:return False
        return not boxes or any(min(b[0][0],b[1][0])<=p['x']<=max(b[0][0],b[1][0]) and min(b[0][1],b[1][1])<=p['z']<=max(b[0][1],b[1][1]) for b in boxes)
    matches=[f['id'] for f in floors[1:] if any(contains(e) for e in f.get('extents',[]))]
    return matches[0] if len(matches)==1 else floors[0]['id']

class Inputs:
    def __init__(self):
        self.events=queue.Queue();self.lock=threading.Lock();self.stop=threading.Event();self.shots='';self.logs='';self.shot_generation=0;self.log_generation=0
        self.thread=threading.Thread(target=self.run,daemon=True,name='Qt prototype location reader');self.thread.start()
    def select_shots(self,path):
        with self.lock:self.shots=str(path);self.shot_generation+=1
    def select_logs(self,path):
        with self.lock:self.logs=str(path);self.log_generation+=1
    def run(self):
        stages=RaidStages(ALIASES);listen_since=time.time();priming=True;sg=lg=-1;last_stamp=0;current=None;offset=0;buffer=b'';next_log_scan=0;shot_error=log_error='';mode=None
        while not self.stop.wait(.3):
            with self.lock:shots,logs,sg_now,lg_now=self.shots,self.logs,self.shot_generation,self.log_generation
            if sg_now!=sg:sg=sg_now;last_stamp=0;shot_error=''
            if lg_now!=lg:lg=lg_now;current=None;offset=0;buffer=b'';next_log_scan=0;log_error='';stages=RaidStages(ALIASES);listen_since=time.time();priming=True;mode=None
            if shots:
                try:
                    latest=None
                    with os.scandir(shots) as entries:
                        for entry in entries:
                            if not entry.is_file() or Path(entry.name).suffix.lower() not in ('.png','.jpg','.jpeg'):continue
                            p=parse_filename(entry.name)
                            if p:
                                stat=entry.stat()
                                if stat.st_mtime_ns>last_stamp and (latest is None or stat.st_mtime_ns>latest[0]):latest=(stat.st_mtime_ns,p,entry.name,stat.st_size,stat.st_ino)
                    if latest:last_stamp=latest[0];self.events.put(('position',sg,dict(latest[1],stamp=last_stamp/1e9,screenshotName=latest[2],screenshotFolder=shots,screenshotStamp=last_stamp,screenshotSize=latest[3],screenshotIdentity=latest[4])))
                    if shot_error:self.events.put(('shot_status',sg,'截图监听已恢复'));shot_error=''
                except OSError as error:
                    if str(error)!=shot_error:shot_error=str(error);self.events.put(('shot_status',sg,'截图目录读取失败：'+str(error)))
            if logs:
                try:
                    if time.monotonic()>=next_log_scan:
                        root=Path(logs);root=root/'Logs' if (root/'Logs').is_dir() else root
                        files=list(root.rglob('*application*.log'))
                        if not files:raise OSError('未找到 application 日志')
                        newest=max(files,key=lambda p:(p.stat().st_mtime_ns,p.name))
                        if newest!=current:current=newest;offset=max(0,current.stat().st_size-2_000_000);buffer=b'';stages=RaidStages(ALIASES);priming=current.stat().st_ctime<listen_since;mode=None
                        next_log_scan=time.monotonic()+2
                    if current:
                        if current.stat().st_size<offset:offset=0;buffer=b'';mode=None
                        with current.open('rb') as stream:stream.seek(offset);data=stream.read(512_000);offset=stream.tell()
                        lines=(buffer+data).split(b'\n');buffer=lines.pop()
                        fresh_lines=b'\n'.join(lines).decode('utf8',errors='replace')
                        event,mode=log_map_event(fresh_lines,mode) if fresh_lines else (None,mode)
                        if not priming and event:self.events.put(('map',lg,event))
                        for event in stages.feed(fresh_lines):
                            if not priming and event['time']>=listen_since:self.events.put(('raid',lg,event))
                        if offset>=current.stat().st_size:priming=False
                    if log_error:self.events.put(('log_status',lg,'日志监听已恢复'));log_error=''
                except OSError as error:
                    if str(error)!=log_error:log_error=str(error);self.events.put(('log_status',lg,'日志读取失败：'+str(error)))
                    next_log_scan=time.monotonic()+2
    def close(self):self.stop.set();self.thread.join(timeout=2)
