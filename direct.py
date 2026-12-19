"""Direct scrcpy 4.1 packet transport over authenticated HTTPS.
No recorder, FFmpeg or additional exposed ports. One capture at a time.
"""
import collections, queue, secrets, socket, struct, subprocess as sp, threading, time

SESSION=1<<63
CONFIG=1<<62
KEY=1<<61
PTS=KEY-1
MAX_PACKET=4*1024*1024
# Browser wire header: kind (u8), timestamp in microseconds (u64), length (u32).
VIDEO_CONFIG, VIDEO_KEY, VIDEO_DELTA, AUDIO_CONFIG, AUDIO_DATA, NOTICE, SIZE, HEARTBEAT, ERROR = range(1,10)

def pack(kind, timestamp=0, payload=b''):
    if len(payload)>MAX_PACKET: raise ValueError('Packet too large')
    return struct.pack('!BQI',kind,timestamp,len(payload))+payload

def read_exact(sock,n,stop):
    data=bytearray()
    last=time.monotonic()
    while len(data)<n:
        if stop.is_set(): raise EOFError('Capture stopped')
        try: chunk=sock.recv(n-len(data))
        except socket.timeout:
            if data and time.monotonic()-last>8: raise TimeoutError('Incomplete scrcpy packet')
            continue
        if not chunk: raise EOFError('scrcpy socket closed')
        data.extend(chunk); last=time.monotonic()
    return bytes(data)

def read_packet(sock,stop,video):
    header=read_exact(sock,12,stop)
    flags,size=struct.unpack('!QI',header)
    if flags&SESSION:
        if not video: raise ValueError('Unexpected audio session header')
        return SIZE,0,header[4:]
    if not 0<size<=MAX_PACKET: raise ValueError('Invalid scrcpy packet size')
    data=read_exact(sock,size,stop)
    if video: kind=VIDEO_CONFIG if flags&CONFIG else VIDEO_KEY if flags&KEY else VIDEO_DELTA
    else: kind=AUDIO_CONFIG if flags&CONFIG else AUDIO_DATA
    return kind, flags&PTS, data

def server_args(device,scid,profile,audio,duplicate=False):
    size,fps,bitrate=profile
    return ['adb','-s',device,'shell','CLASSPATH=/data/local/tmp/shieldhub-scrcpy.jar',
            'app_process','/','com.genymobile.scrcpy.Server','4.1',
            'scid='+scid,'tunnel_forward=true','control=false',
            'send_device_meta=false','send_dummy_byte=true','send_stream_meta=true',
            'send_frame_meta=true','video_codec=h264','audio='+str(audio).lower(),
            *(['audio_source=playback','audio_dup=true'] if audio and duplicate else []),
            'audio_codec=aac','max_size='+str(size),'max_fps='+str(fps),
            'video_bit_rate='+str(int(bitrate[:-1])*1000000),
            'video_codec_options=i-frame-interval=1','log_level=info']

class DirectCapture:
    def __init__(self,hub,profile,mode):
        self.hub=hub; self.profile=profile; self.mode=mode
        self.stop=threading.Event(); self.q=queue.Queue(maxsize=12)
        self.port=None; self.proc=None; self.sockets=[]; self.threads=[]
        self.scid=secrets.token_hex(4)
        # scrcpy SCID must be a nonnegative Java int.
        self.scid=f'{int(self.scid,16)&0x7fffffff:08x}'
    def put(self,kind,ts=0,data=b''):
        try: self.q.put((kind,ts,data),timeout=.3)
        except queue.Full:
            self.stop.set()
            raise RuntimeError('Client too slow for live stream')
    def connect(self,first):
        deadline=time.monotonic()+10
        while not self.stop.is_set() and time.monotonic()<deadline:
            if self.proc.poll() is not None: raise RuntimeError('scrcpy server exited')
            sock=None
            try:
                sock=socket.create_connection(('127.0.0.1',self.port),timeout=1)
                sock.settimeout(1)
                if first and sock.recv(1)!=b'\0': raise OSError('Waiting for scrcpy')
                self.sockets.append(sock); return sock
            except OSError:
                if sock: sock.close()
                if not first: raise
                self.stop.wait(.15)
        raise TimeoutError('scrcpy tunnel did not open')
    def start(self):
        if not self.hub.connect(): raise RuntimeError('ADB no autorizado o Shield desconectada')
        d=self.hub.device
        r=self.hub.adb('-s',d,'push','/opt/scrcpy/scrcpy-server','/data/local/tmp/shieldhub-scrcpy.jar')
        if r.returncode: raise RuntimeError('No se pudo enviar scrcpy-server')
        r=self.hub.adb('-s',d,'forward','tcp:0','localabstract:scrcpy_'+self.scid)
        port=r.stdout.strip()
        if r.returncode or not port.isdigit() or not 1<=int(port)<=65535: raise RuntimeError('No se pudo crear túnel ADB local')
        self.port=int(port)
        audio=self.mode!='off'
        self.proc=sp.Popen(server_args(d,self.scid,self.profile,audio,duplicate=self.mode=='dup'),stdin=sp.DEVNULL)
        video=self.connect(True)
        sound=self.connect(False) if audio else None
        for sock,is_video in ((video,True),(sound,False)):
            if sock is not None:
                t=threading.Thread(target=self.read_stream,args=(sock,is_video),daemon=True)
                self.threads.append(t); t.start()
    def read_stream(self,sock,video):
        try:
            codec=read_exact(sock,4,self.stop)
            if not video and codec in (b'\0\0\0\0',b'\0\0\0\1'):
                if self.mode=='aac': self.put(ERROR,0,b'Android 11 no permite iniciar el audio. Despierta y desbloquea la Shield.')
                elif self.mode=='dup': self.put(NOTICE,0,b'No se pudo duplicar el audio. La web sigue solo con video.')
                else: self.put(NOTICE,0,b'Audio no disponible; solo video. Despierta la Shield y vuelve a iniciar.')
                return
            if codec!=(b'h264' if video else b'\0aac'): raise ValueError('Codec inesperado')
            while not self.stop.is_set():
                self.put(*read_packet(sock,self.stop,video))
        except (OSError,EOFError,ValueError,RuntimeError) as e:
            if not self.stop.is_set():
                try: self.put(ERROR if video or self.mode=='aac' else NOTICE,0,str(e).encode()[:300])
                except RuntimeError: pass
    def close(self):
        self.stop.set()
        for sock in self.sockets:
            try: sock.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            sock.close()
        for t in self.threads: t.join(timeout=1)
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=3)
            except sp.TimeoutExpired: self.proc.kill(); self.proc.wait()
        if self.port:
            try: self.hub.adb('-s',self.hub.device,'forward','--remove','tcp:'+str(self.port))
            except (OSError,sp.TimeoutExpired): pass

# Shared preview: a fixed number of isolated, bounded subscriber queues.
MAX_VIEWERS=8
SUBSCRIBER_BYTES=8*1024*1024
SUBSCRIBER_PACKETS=64

class Subscriber:
    def __init__(self,audio):
        self.audio=audio
        self.closed=threading.Event()
        self.condition=threading.Condition()
        self.queue=collections.deque()
        self.bytes=0
        self.wait_key=True

    def close(self):
        with self.condition:
            self.closed.set()
            self.queue.clear()
            self.bytes=0
            self.condition.notify_all()

    def offer(self,packet):
        kind,_,data=packet
        if not self.audio and kind in (AUDIO_CONFIG,AUDIO_DATA,NOTICE): return True
        if kind==VIDEO_CONFIG: self.wait_key=True
        if kind==VIDEO_DELTA and self.wait_key: return True
        if kind==VIDEO_KEY: self.wait_key=False
        with self.condition:
            if self.closed.is_set(): return False
            if len(self.queue)>=SUBSCRIBER_PACKETS or self.bytes+len(data)>SUBSCRIBER_BYTES:
                self.close()
                return False
            self.queue.append(packet)
            self.bytes+=len(data)
            self.condition.notify()
            return True

    def get(self,timeout=1):
        with self.condition:
            self.condition.wait_for(lambda:self.queue or self.closed.is_set(),timeout)
            if not self.queue: raise queue.Empty()
            packet=self.queue.popleft()
            self.bytes-=len(packet[2])
            return packet

class SharedCapture(DirectCapture):
    """One scrcpy process, independent viewers; no disk and no unbounded GOP."""
    def __init__(self,hub,profile,mode):
        super().__init__(hub,profile,mode)
        self.guard=threading.RLock()
        self.subscribers=set()
        self.config={}
        self.last_key=None
        self.key_is_current=False
        self.audio_notice=None
        self.failed=False

    def subscribe(self,audio):
        with self.guard:
            if self.stop.is_set() or self.failed or len(self.subscribers)>=MAX_VIEWERS: return None
            sub=Subscriber(audio)
            for kind in (SIZE,VIDEO_CONFIG,AUDIO_CONFIG):
                if kind in self.config: sub.offer(self.config[kind])
            if self.audio_notice: sub.offer(self.audio_notice)
            if self.last_key is not None:
                # A cached IDR can show a still picture instantly. Never send
                # live dependent frames until a fresh IDR if deltas were missed.
                sub.offer(self.last_key)
                sub.wait_key=not self.key_is_current
            if sub.closed.is_set(): return None
            self.subscribers.add(sub)
            return sub

    def unsubscribe(self,sub):
        with self.guard:
            sub.close()
            self.subscribers.discard(sub)
            if not self.subscribers: self.stop.set()

    def count(self):
        with self.guard: return len(self.subscribers)

    def put(self,kind,ts=0,data=b''):
        packet=(kind,ts,data)
        with self.guard:
            if self.stop.is_set() or self.failed: return
            if kind in (SIZE,VIDEO_CONFIG,AUDIO_CONFIG):
                self.config[kind]=packet
                if kind in (SIZE,VIDEO_CONFIG):
                    self.last_key=None
                    self.key_is_current=False
            elif kind==VIDEO_KEY:
                self.last_key=packet
                self.key_is_current=True
            elif kind==VIDEO_DELTA:
                self.key_is_current=False
            elif kind==NOTICE:
                self.audio_notice=packet
            elif kind==ERROR:
                self.failed=True
            for sub in tuple(self.subscribers):
                if not sub.offer(packet): self.subscribers.discard(sub)
            if not self.subscribers: self.stop.set()

    def serve(self):
        try:
            self.start()
            while not self.stop.wait(.5) and not self.hub.stop.is_set():
                if self.failed or self.proc.poll() is not None: break
            if not self.stop.is_set() and not self.hub.stop.is_set() and not self.failed:
                self.put(ERROR,0,b'Captura finalizada; vuelve a conectar.')
        except (OSError,RuntimeError,sp.TimeoutExpired) as e:
            self.put(ERROR,0,str(e).encode()[:300])
        finally:
            # Handler drains the terminal ERROR (if any), then exits. Only
            # this worker may close scrcpy and release the global capture slot.
            self.stop.set()
            try: self.close()
            finally:
                with self.hub.lock:
                    if self.hub.shared is self: self.hub.shared=None
                    self.hub.capture_lock.release()
