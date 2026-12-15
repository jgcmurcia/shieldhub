"""Direct scrcpy 4.1 packet transport over authenticated HTTPS.
No recorder, FFmpeg or additional exposed ports. One capture at a time.
"""
import queue, secrets, socket, struct, subprocess as sp, threading, time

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

def server_args(device,scid,profile,audio):
    size,fps,bitrate=profile
    return ['adb','-s',device,'shell','CLASSPATH=/data/local/tmp/shieldhub-scrcpy.jar',
            'app_process','/','com.genymobile.scrcpy.Server','4.1',
            'scid='+scid,'tunnel_forward=true','control=false',
            'send_device_meta=false','send_dummy_byte=true','send_stream_meta=true',
            'send_frame_meta=true','video_codec=h264','audio='+str(audio).lower(),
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
        self.proc=sp.Popen(server_args(d,self.scid,self.profile,audio),stdin=sp.DEVNULL)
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
