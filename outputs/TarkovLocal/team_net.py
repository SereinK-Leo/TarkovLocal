"""Authenticated encrypted room relay over a single ordinary TCP connection.

The relay binds loopback only: FRP forwards to its local TCP port.
No screenshots, files, logs, account credentials or frpc access keys are sent.
"""
import base64,hashlib,hmac,json,math,queue,re,secrets,socket,socketserver,struct,threading,time
from collections import deque
from plan_data import board_data
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from urllib.parse import urlparse,parse_qs,urlencode

PORT=17960
VERSION=3
MAX_FRAME=1048576
PALETTE=('#5edbff','#ffb86b','#c4a1ff','#78e6a5','#ff8fbc','#f2df78','#8da8ff','#e4e8ec')

class RoomError(Exception):pass
class AuthenticationError(RoomError):pass

def new_room_key():return secrets.token_urlsafe(24)
def check_key(key):
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',key):raise RoomError('房间口令格式不正确，请复制完整邀请或口令')
    return key.encode('ascii')
def b64(value):return base64.urlsafe_b64encode(value).decode('ascii')
def unb64(value,length):
    try:result=base64.b64decode(value,altchars=b'-_',validate=True)
    except (ValueError,TypeError):raise RoomError('无效的认证消息')
    if len(result)!=length:raise RoomError('无效的认证消息长度')
    return result
def recv_exact(sock,n):
    data=bytearray()
    while len(data)<n:
        chunk=sock.recv(n-len(data))
        if not chunk:raise EOFError('连接已关闭')
        data.extend(chunk)
    return bytes(data)
def read_line(sock):
    data=bytearray()
    while len(data)<2048:
        ch=recv_exact(sock,1)
        if ch==b'\n':
            try:value=json.loads(data)
            except (ValueError,UnicodeError):raise RoomError('认证消息格式错误')
            if not isinstance(value,dict):raise RoomError('认证消息格式错误')
            return value
        data.extend(ch)
    raise RoomError('认证消息过长')
def write_line(sock,value):sock.sendall(json.dumps(value,separators=(',',':')).encode()+b'\n')

class SecureChannel:
    def __init__(self,sock,key,server_nonce,client_nonce,is_server):
        material=HKDF(algorithm=hashes.SHA256(),length=64,salt=server_nonce+client_nonce,info=b'TarkovLocal/team/v3').derive(check_key(key))
        self.sock=sock;self.tx=AESGCM(material[32:] if is_server else material[:32]);self.rx=AESGCM(material[:32] if is_server else material[32:])
        self.tx_seq=0;self.rx_seq=0;self.lock=threading.Lock()
    def send(self,value):
        data=json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8')
        if len(data)>MAX_FRAME-32:raise RoomError('消息过大')
        with self.lock:
            seq=struct.pack('!Q',self.tx_seq);nonce=b'\0'*4+seq
            encrypted=self.tx.encrypt(nonce,data,b'TarkovLocal/team/v3'+seq)
            frame=seq+encrypted;self.sock.sendall(struct.pack('!I',len(frame))+frame);self.tx_seq+=1
    def recv(self):
        length=struct.unpack('!I',recv_exact(self.sock,4))[0]
        if not 24<=length<=MAX_FRAME:raise RoomError('消息大小不合法')
        frame=recv_exact(self.sock,length);seq=frame[:8]
        if struct.unpack('!Q',seq)[0]!=self.rx_seq:raise RoomError('消息序号不合法')
        try:value=json.loads(self.rx.decrypt(b'\0'*4+seq,frame[8:],b'TarkovLocal/team/v3'+seq))
        except Exception as e:raise RoomError('联机消息校验失败') from e
        self.rx_seq+=1
        if not isinstance(value,dict):raise RoomError('消息格式错误')
        return value

def authenticate_server(sock,key):
    secret=check_key(key);nonce=secrets.token_bytes(32)
    write_line(sock,dict(v=VERSION,challenge=b64(nonce)))
    value=read_line(sock)
    if value.get('v')!=VERSION:raise RoomError('联机协议版本不一致')
    client=unb64(value.get('nonce'),32);proof=unb64(value.get('proof'),32)
    if not hmac.compare_digest(proof,hmac.digest(secret,b'client'+nonce+client,'sha256')):raise AuthenticationError('房间口令不正确')
    write_line(sock,dict(proof=b64(hmac.digest(secret,b'server'+nonce+client,'sha256'))))
    return SecureChannel(sock,key,nonce,client,True)
def authenticate_client(sock,key):
    secret=check_key(key);hello=read_line(sock)
    if hello.get('v')!=VERSION:raise RoomError('联机协议版本不一致，请让队友更新程序')
    nonce=unb64(hello.get('challenge'),32);client=secrets.token_bytes(32)
    write_line(sock,dict(v=VERSION,nonce=b64(client),proof=b64(hmac.digest(secret,b'client'+nonce+client,'sha256'))))
    try:reply=read_line(sock)
    except (EOFError,ConnectionResetError):raise AuthenticationError('房间口令不正确或房主已关闭房间')
    proof=unb64(reply.get('proof'),32)
    if not hmac.compare_digest(proof,hmac.digest(secret,b'server'+nonce+client,'sha256')):raise AuthenticationError('无法验证房间口令')
    return SecureChannel(sock,key,nonce,client,False)

def nickname(value):
    if not isinstance(value,str):raise RoomError('昵称格式错误')
    value=''.join(c for c in value.strip() if c.isprintable())[:20]
    if not value:raise RoomError('请输入昵称')
    return value
def validate_state(value):
    if value is None:return None
    if not isinstance(value,dict):raise RoomError('位置格式错误')
    result={}
    for key in ('x','y','z'):
        n=value.get(key)
        if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or abs(n)>1e6:raise RoomError('位置坐标不合法')
        result[key]=float(n)
    q=value.get('q')
    if not isinstance(q,list) or len(q)!=4 or not all(isinstance(n,(int,float)) and not isinstance(n,bool) and math.isfinite(n) and abs(n)<10 for n in q):raise RoomError('朝向格式错误')
    norm=math.sqrt(sum(n*n for n in q))
    if norm<.01:raise RoomError('朝向格式错误')
    result['q']=[n/norm for n in q]
    for key,pattern in [('map',r'[a-z0-9-]{1,48}'),('floor',r'[A-Za-z0-9_.-]{1,64}')]:
        v=value.get(key)
        if not isinstance(v,str) or not re.fullmatch(pattern,v):raise RoomError('地图或楼层格式错误')
        result[key]=v
    age=value.get('age',0)
    if isinstance(age,bool) or not isinstance(age,(int,float)) or not math.isfinite(age) or not 0<=age<=2592000:raise RoomError('位置时间格式错误')
    result['age']=float(age);return result

def split_address(address):
    address=address.strip()
    if address.startswith('['):
        match=re.fullmatch(r'\[([^\]]+)\]:(\d+)',address)
        if not match:raise RoomError('IPv6 地址应为 [地址]:端口')
        host,port=match.groups()
    else:
        try:host,port=address.rsplit(':',1)
        except ValueError:raise RoomError('请输入 FRP 的 域名:端口')
    try:port=int(port)
    except ValueError:raise RoomError('端口应为数字')
    if not host or len(host)>253 or any(c.isspace() for c in host) or any(c in host for c in '/?#@') or not 1<=port<=65535:raise RoomError('联机地址或端口格式错误')
    return host,port
def make_invite(address,key):
    split_address(address);check_key(key)
    return 'tarkov-team://join?'+urlencode(dict(server=address,key=key))
def parse_invite(text):
    parsed=urlparse(text.strip())
    if parsed.scheme!='tarkov-team' or parsed.netloc!='join':raise RoomError('不是有效的小地图邀请')
    data=parse_qs(parsed.query);address=data.get('server',[''])[0];key=data.get('key',[''])[0]
    split_address(address);check_key(key);return address,key

class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address=True;daemon_threads=True
    def __init__(self,*args,**kwargs):self.slots=threading.BoundedSemaphore(24);super().__init__(*args,**kwargs)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):request.close();return
        try:super().process_request(request,address)
        except Exception:self.slots.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.slots.release()
    def handle_error(self,*args):pass

class RelayRoom:
    def __init__(self,port=PORT,key=None,max_members=8,mode='pve'):
        if mode not in ('pve','pvp'):raise RoomError('房间模式不正确')
        self.mode=mode
        self.key=key or new_room_key();check_key(self.key);self.max_members=max(1,min(8,max_members))
        self.lock=threading.RLock();self.members={};self.stop_event=threading.Event();self.room_id=secrets.token_hex(8)
        self.boards_version=0;self.clear_epoch=0;self.clear_events=deque(maxlen=64)
        room=self
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):room.handle(self.request)
        self.server=_Server(('127.0.0.1',int(port)),Handler)
        self.port=self.server.server_address[1];self.threads=[]
    def start(self):
        for target in (lambda:self.server.serve_forever(poll_interval=.2),self.broadcast_loop):
            thread=threading.Thread(target=target,daemon=True);thread.start();self.threads.append(thread)
        return self
    def snapshot(self):
        now=time.monotonic()
        with self.lock:
            return [dict(id=m['id'],name=m['name'],color=m['color'],state=({**m['state'],'age':m['state']['age']+now-m['updated']} if m['state'] else None)) for m in self.members.values() if m['ready']]
    def clear_drawings(self,map_key,floor=None):
        """Host-only in-process operation; no client network command can call this."""
        with self.lock:
            self.clear_epoch+=1;self.boards_version+=1
            self.clear_events.append(dict(epoch=self.clear_epoch,map=map_key,floor=floor))
            for member in self.members.values():
                board=member.get('board')
                if board and board['map']==map_key:
                    member['board']={**board,'strokes':[s for s in board['strokes'] if floor is not None and s['floor']!=floor]}
    def handle(self,sock):
        ident=None;member=None;sock.settimeout(8)
        try:
            channel=authenticate_server(sock,self.key);join=channel.recv()
            if join.get('op')!='join':raise RoomError('缺少加入房间消息')
            if join.get('mode')!=self.mode:channel.send(dict(op='error',message='房间模式为 '+self.mode.upper()+'，请先切换相同模式再加入'));return
            name=nickname(join.get('name'));wanted=join.get('color')
            with self.lock:
                if len(self.members)>=self.max_members:channel.send(dict(op='error',message='房间已满（最多8人，含房主）'));return
                used_names={m['name'] for m in self.members.values()};base=name
                i=2
                while name in used_names:name=base[:16]+' #'+str(i);i+=1
                used={m['color'] for m in self.members.values()};color=wanted if wanted in PALETTE and wanted not in used else next(c for c in PALETTE if c not in used)
                ident=secrets.token_hex(8);member=dict(id=ident,name=name,color=color,state=None,updated=time.monotonic(),ready=False,channel=channel,sock=sock,out=queue.Queue(maxsize=1),closed=threading.Event(),board=None,boards_sent=-1)
                self.members[ident]=member
            channel.send(dict(op='welcome',self_id=ident,color=color,name=name,room_id=self.room_id,clear_epoch=self.clear_epoch,mode=self.mode))
            with self.lock:member['ready']=True;self.boards_version+=1
            writer=threading.Thread(target=self.writer,args=(member,),daemon=True);writer.start()
            last=0
            while not self.stop_event.is_set() and not member['closed'].is_set():
                msg=channel.recv();now=time.monotonic()
                if now-last<.12:raise RoomError('位置更新过于频繁')
                last=now
                if msg.get('op')!='position':raise RoomError('未知联机消息')
                if 'name' in msg:
                    requested=nickname(msg['name'])
                    with self.lock:
                        used={m['name'] for mid,m in self.members.items() if mid!=ident};base=requested;i=2
                        while requested in used:requested=base[:16]+' #'+str(i);i+=1
                        if member['name']!=requested:member['name']=requested;self.boards_version+=1
                state=validate_state(msg.get('state'))
                board=board_data(msg.get('board')) if 'board' in msg else None
                with self.lock:
                    member['state']=state;member['updated']=now
                    if 'board' in msg and msg.get('clear_epoch')==self.clear_epoch:
                        member['board']=board;self.boards_version+=1
        except (OSError,EOFError,RoomError,ValueError,TypeError):pass
        finally:
            if member:member['closed'].set()
            if ident:
                with self.lock:self.members.pop(ident,None);self.boards_version+=1
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            sock.close()
    def writer(self,member):
        try:
            while not member['closed'].is_set() and not self.stop_event.is_set():
                try:payload=member['out'].get(timeout=.5)
                except queue.Empty:continue
                member['channel'].send(payload)
                if 'boards' in payload:member['boards_sent']=payload['boards_version']
        except (OSError,RoomError):
            member['closed'].set()
            try:member['sock'].shutdown(socket.SHUT_RDWR)
            except OSError:pass
    def broadcast_loop(self):
        while not self.stop_event.wait(.5):
            payload=dict(op='room',members=self.snapshot())
            with self.lock:
                members=list(self.members.values());version=self.boards_version;epoch=self.clear_epoch;events=list(self.clear_events)
                boards=[dict(owner=m['id'],name=m['name'],color=m['color'],board=m['board']) for m in members if m['ready'] and m.get('board')]
            for member in members:
                if not member['ready']:continue
                outgoing={**payload,'clear_epoch':epoch}
                if member['boards_sent']!=version:outgoing.update(boards=boards,boards_version=version,clear_events=events)
                try:member['out'].put_nowait(outgoing)
                except queue.Full:
                    try:member['out'].get_nowait()
                    except queue.Empty:pass
                    try:member['out'].put_nowait(outgoing)
                    except queue.Full:pass
    def close(self):
        if self.stop_event.is_set():return
        self.stop_event.set()
        with self.lock:members=list(self.members.values())
        for m in members:
            m['closed'].set()
            try:m['sock'].shutdown(socket.SHUT_RDWR)
            except OSError:pass
        if self.threads:self.server.shutdown()
        self.server.server_close()
        for thread in self.threads:thread.join(timeout=1)

class RoomClient:
    def __init__(self,address,key,name,color=PALETTE[0],mode='pve'):
        if mode not in ('pve','pvp'):raise RoomError('联机模式不正确')
        self.mode=mode
        self.host,self.port=split_address(address);check_key(key);self.key=key;self.name=nickname(name);self.color=color
        self.lock=threading.RLock();self.stop_event=threading.Event();self.sock=None;self.self_id=None;self.members=[];self.status='正在连接';self.connected=False;self.terminal_error=False
        self.local_state=None;self.local_at=time.monotonic();self.remote_at=time.monotonic();self.version=0
        self.local_board=None;self.board_serial=0;self.boards=[];self.clear_epoch=0;self.room_id=None;self.board_clears=[]
        self.thread=threading.Thread(target=self.run,daemon=True)
    def start(self):self.thread.start();return self
    def rename(self,name):
        name=nickname(name)
        with self.lock:self.name=name;self.rename_pending=name;self.version+=1
    def set_state(self,state):
        state=validate_state(state)
        with self.lock:self.local_state=state;self.local_at=time.monotonic()
    def set_board(self,board):
        board=board_data(board)
        with self.lock:
            if board!=self.local_board:self.local_board=board;self.board_serial+=1
    def pending_board_clears(self):
        with self.lock:return list(self.board_clears)
    def ack_board_clears(self,epoch):
        with self.lock:self.board_clears=[e for e in self.board_clears if e['epoch']>epoch];self.board_serial+=1
    def board_view(self):
        with self.lock:return list(self.boards)
    def view(self):
        with self.lock:
            delta=time.monotonic()-self.remote_at
            return dict(connected=self.connected,status=self.status,self_id=self.self_id,color=self.color,name=self.name,version=self.version,members=[{**m,'state':({**m['state'],'age':m['state']['age']+delta} if m['state'] else None)} for m in self.members])
    def set_status(self,status,connected=False):
        with self.lock:self.status=status;self.connected=connected;self.version+=1
    def run(self):
        delay=1
        while not self.stop_event.is_set():
            try:
                self.set_status('正在连接' if delay==1 else '正在重新连接')
                sock=socket.create_connection((self.host,self.port),timeout=5)
                with self.lock:self.sock=sock
                sock.settimeout(8);sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                channel=authenticate_client(sock,self.key)
                channel.send(dict(op='join',name=self.name,color=self.color,mode=self.mode))
                welcome=channel.recv()
                if welcome.get('op')=='error':raise AuthenticationError(str(welcome.get('message','加入失败')))
                if welcome.get('op')!='welcome':raise RoomError('房间响应不正确')
                with self.lock:
                    self.self_id=welcome['self_id'];self.color=welcome['color'];self.name=welcome['name']
                    if self.room_id!=welcome['room_id']:self.clear_epoch=int(welcome.get('clear_epoch',0));self.board_clears=[]
                    self.room_id=welcome['room_id']
                self.set_status('已连接',True);delay=1;last=0;board_sent=-1
                # The server publishes a snapshot every half second, so no GUI thread waits on TCP.
                while not self.stop_event.is_set():
                    now=time.monotonic()
                    if now-last>=.8:
                        with self.lock:
                            state={**self.local_state,'age':self.local_state['age']+now-self.local_at} if self.local_state else None
                            outgoing=dict(op='position',state=state)
                            if getattr(self,'rename_pending',None):outgoing['name']=self.rename_pending;self.rename_pending=None
                            if self.board_serial!=board_sent and not self.board_clears:
                                outgoing.update(board=self.local_board,clear_epoch=self.clear_epoch);board_sent=self.board_serial
                        channel.send(outgoing);last=now
                    payload=channel.recv()
                    if payload.get('op')=='error':raise RoomError(str(payload.get('message','联机错误')))
                    if payload.get('op')!='room' or not isinstance(payload.get('members'),list):raise RoomError('房间数据不正确')
                    members=payload['members']
                    if len(members)>8:raise RoomError('房间人数不正确')
                    safe=[]
                    for member in members:
                        if not isinstance(member,dict) or not re.fullmatch(r'[a-f0-9]{16}',str(member.get('id',''))) or member.get('color') not in PALETTE:raise RoomError('队员数据不正确')
                        safe.append(dict(id=member['id'],name=nickname(member.get('name')),color=member['color'],state=validate_state(member.get('state'))))
                    if 'boards' in payload:
                        boards=payload['boards']
                        if not isinstance(boards,list) or len(boards)>8:raise RoomError('共享规划数量不正确')
                        clean=[]
                        for entry in boards:
                            if not re.fullmatch(r'[a-f0-9]{16}',str(entry.get('owner',''))) or entry.get('color') not in PALETTE:raise RoomError('共享规划作者不正确')
                            clean.append(dict(owner=entry['owner'],name=nickname(entry.get('name')),color=entry['color'],board=board_data(entry.get('board'))))
                        with self.lock:
                            self.boards=clean
                            for event in payload.get('clear_events',[]):
                                epoch=event.get('epoch',0)
                                if isinstance(epoch,int) and epoch>self.clear_epoch:
                                    self.board_clears.append(dict(epoch=epoch,map=event['map'],floor=event.get('floor')));self.clear_epoch=epoch
                                    board_sent=-1
                    with self.lock:
                        self.members=safe;self.remote_at=time.monotonic();self.version+=1
                        me=next((m for m in safe if m['id']==self.self_id),None)
                        if me and not getattr(self,'rename_pending',None):self.name=me['name']
            except AuthenticationError as e:
                self.terminal_error=True;self.set_status(str(e));break
            except (OSError,EOFError,RoomError,ValueError,KeyError,TypeError):
                if not self.stop_event.is_set():self.set_status('连接中断，正在重试')
            finally:
                with self.lock:sock=self.sock;self.sock=None;self.members=[];self.boards=[];self.connected=False;self.version+=1
                if sock:
                    try:sock.close()
                    except OSError:pass
            if self.stop_event.wait(delay):break
            delay=min(8,delay*2)
        if self.stop_event.is_set():self.set_status('已离开房间')
    def close(self):
        self.stop_event.set()
        with self.lock:sock=self.sock
        if sock:
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            sock.close()
        if self.thread.is_alive():self.thread.join(timeout=.5)

def self_test():
    """Exercise the packaged encryption runtime with two loopback clients."""
    room=RelayRoom(port=0).start();clients=[]
    try:
        address=f'127.0.0.1:{room.port}'
        clients=[RoomClient(address,room.key,'测试甲').start(),RoomClient(address,room.key,'测试乙').start()]
        for i,client in enumerate(clients):client.set_state(dict(x=i*10,y=3,z=20,q=[0,0,0,1],map='customs',floor='main',age=i*40))
        until=time.monotonic()+8
        while time.monotonic()<until:
            people=clients[0].view()['members']
            if len(people)==2 and all(p['state'] for p in people):
                assert len({p['color'] for p in people})==2
                assert {p['name'] for p in people}=={'测试甲','测试乙'}
                return dict(ok=True,clients=2,encryption='AES-256-GCM',relay='loopback TCP',unique_colors=True)
            time.sleep(.05)
        raise RoomError('双客户端本机测试未完成')
    finally:
        for client in clients:client.close()
        room.close()
