"""Explicit application-log raid stages and nonblocking generated audio."""
import re,io,wave,math,struct,threading
from task_log import parse_time

SCENES={'sandbox_start':'ground-zero','sandbox':'ground-zero','sandbox_high':'ground-zero','shopping_mall':'interchange','customs':'customs','factory_day':'factory','factory_night':'factory','woods':'woods','shoreline':'shoreline','rezerv_base':'reserve','city':'streets-of-tarkov','laboratory':'the-lab','lighthouse':'lighthouse','labyrinth':'the-labyrinth','terminal':'terminal','icebreaker':'icebreaker'}

def line_map(line,aliases,*,raw=False):
    scene=re.search(r'\bscene preset path:\s*maps/([\w-]+)\.bundle\b',line,re.I)
    if scene:
        name=re.sub(r'_preset$','',scene[1].lower())
        return name if raw else SCENES.get(name) or aliases.get(name)
    transit=re.search(r'\[Transit\].*?\bLocations:\s*([\w-]+)\s*->',line,re.I)
    if transit:
        # Transit lines describe the origin. The next scene confirms arrival.
        return None if raw else aliases.get(transit[1].lower()) or SCENES.get(transit[1].lower())
    match=re.search(r'''(?:\bLocation\s*[:=]\s*["']?|"location"\s*:\s*")([A-Za-z0-9_-]+)''',line,re.I)
    if not match:return None
    name=match[1].lower()
    return name if raw else aliases.get(name) or SCENES.get(name)

def parse_log_map(text,aliases,*,raw=False):
    for line in reversed(text.splitlines()):
        value=line_map(line,aliases,raw=raw)
        if value:return value
    return None

class RaidStages:
    def __init__(self,aliases):
        self.aliases=aliases;self.raid=None;self.map=None;self.started=False;self.scene_seen=False;self.last_scene=None
    def feed(self,text):
        events=[]
        for line in text.splitlines():
            if '|application|' not in line or not parse_time(line):continue
            stamp=parse_time(line)
            if 'PrepareSelectedProfileLocally ProfileId:' in line or 'Local game matching cancelled.' in line or 'Network game matching aborted.' in line:
                self.raid=None;self.map=None;self.started=False;self.scene_seen=False;continue
            if '|application|MatchingCompleted:' in line:
                if self.started or self.scene_seen:self.raid=None;self.map=None;self.started=False;self.scene_seen=False
                continue
            if 'scene preset path:' in line.lower() or '[Transit]' in line and 'Locations:' in line:
                value=line_map(line,self.aliases)
                if not value:continue
                if 'scene preset path:' in line.lower():
                    marker=(stamp,value)
                    if marker==self.last_scene:continue
                    self.last_scene=marker
                if self.raid is None or self.started:
                    self.raid=('loading',stamp);self.started=False;self.map=value;self.scene_seen=True
                    events.append(dict(stage='connected',map=value,time=stamp,source='loading'))
                else:self.map=value;self.scene_seen=True
                continue
            if 'TRACE-NetworkGameCreate profileStatus:' in line and re.search(r'Status:\s*Busy\b',line):
                sid=re.search(r'\bSid:\s*([^,\s\x27]+)',line);loc=re.search(r'\bLocation:\s*([\w-]+)',line)
                key=sid[1] if sid else line
                if key!=self.raid:
                    promoted=self.raid is not None and self.scene_seen and not self.started
                    self.raid=key;self.started=False;self.map=self.aliases.get(loc[1].lower()) if loc else self.map if promoted else None
                    if not promoted:events.append(dict(stage='connected',map=self.map,time=stamp,source='server'))
            elif re.search(r'\|application\|GameStarted:',line) and self.raid and not self.started:
                self.started=True;events.append(dict(stage='started',map=self.map,time=parse_time(line)))
        return events

def tone_bytes(stage,volume):
    volume=max(0,min(100,float(volume)))/100
    notes=[(392,.12),(0,.06),(392,.12)] if stage=='connected' else [(523,.15),(0,.07),(659,.22)]
    samples=[];rate=22050
    for hz,duration in notes:
        length=int(rate*duration)
        for i in range(length):
            fade=min(1,i/(rate*.012),(length-1-i)/(rate*.03))
            samples.append(int(14000*volume*fade*math.sin(2*math.pi*hz*i/rate)) if hz else 0)
    out=io.BytesIO()
    with wave.open(out,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate);wav.writeframes(struct.pack('<'+'h'*len(samples),*samples))
    return out.getvalue()

_sound_lock=threading.Lock()
def play_tone(stage,volume=65):
    def run():
        try:
            import winsound
            with _sound_lock:winsound.PlaySound(tone_bytes(stage,volume),winsound.SND_MEMORY|winsound.SND_NODEFAULT)
        except (ImportError,RuntimeError,ValueError):pass
    threading.Thread(target=run,daemon=True,name='Raid notification sound').start()
