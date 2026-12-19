"""Private Shield live gateway. No user-controlled subprocess arguments."""
import direct
import base64, collections, hmac, ipaddress, json, os, re, secrets, signal, ssl, subprocess as sp, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT=Path(os.getenv('LIVE_ROOT','/live')); STATIC=Path(__file__).parent/'web'
PROFILES={'480':(854,25,'1M'),'720':(1280,30,'4M'),'1080':(1920,30,'6M'),'1080-60':(1920,60,'8M')}
AUDIO_MODES={'auto','aac','off'}
KEYS={'home':3,'back':4,'up':19,'down':20,'left':21,'right':22,'ok':23,'play':85,'rewind':89,'forward':90,'volumeup':24,'volumedown':25,'mute':164,'menu':82,'power':26,'sleep':223,'wake':224,'channelup':166,'channeldown':167}

def device_address(value):
    host, sep, port=value.partition(':'); ip=ipaddress.IPv4Address(host)
    if not sep or not port.isdecimal() or not 1<=int(port)<=65535 or not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')): raise ValueError('SHIELD must be a private IPv4:port')
    return f'{ip}:{int(port)}'

def origin_address(value):
    u=urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment: raise ValueError('PUBLIC_ORIGIN must be an HTTPS origin')
    return f'https://{u.netloc}'

def terminate(p):
    if p and p.poll() is None:
        p.terminate()
        try: p.wait(timeout=4)
        except sp.TimeoutExpired: p.kill(); p.wait()

def scrcpy_command(device, profile, fifo, audio=True, duplicate=False):
    size,fps,bitrate=PROFILES[profile]
    return ['/opt/scrcpy/scrcpy','-s',device,'--video-codec=h264',('--audio-codec=aac' if audio else '--no-audio'),*(['--audio-source=playback','--audio-dup'] if audio and duplicate else []),'--max-size='+str(size),'--max-fps='+str(fps),'--video-bit-rate='+bitrate,'--video-codec-options=i-frame-interval=1','--no-playback','--no-window','--no-control','--record-format=mkv','--record='+str(fifo)]

def ffmpeg_command(fifo, folder, audio=True):
    return ['ffmpeg','-nostdin','-hide_banner','-loglevel','warning','-probesize','1000000','-analyzeduration','1000000','-protocol_whitelist','file,pipe','-f','matroska','-i',str(fifo),'-map','0:v:0',*(['-map','0:a:0?'] if audio else ['-an']),'-c','copy','-f','hls','-hls_time','2','-hls_list_size','5','-hls_delete_threshold','2','-hls_flags','delete_segments+omit_endlist+temp_file','-hls_segment_filename',str(folder/'seg%09d.ts'),str(folder/'live.m3u8')]

class Hub:
    def __init__(self, device, origin, password):
        self.device=device_address(device); self.origin=origin_address(origin)
        if len(password)<24: raise ValueError('Password too short')
        self.auth='Basic '+base64.b64encode(('shield:'+password).encode()).decode(); self.lock=threading.RLock(); self.control=threading.Lock(); self.capture_lock=threading.Lock(); self.stop=threading.Event(); self.leases={}; self.profile='720'; self.audio_mode='auto'; self.audio_actual=None; self.generation=None; self.generation_config=None; self.state='idle'; self.error=''; self.lastkey=0; self.failures=collections.deque(); self.auth_lock=threading.Lock()
    def auth_limited(self):
        now=time.monotonic()
        with self.auth_lock:
            while self.failures and now-self.failures[0]>60: self.failures.popleft()
            if len(self.failures)>=20: return True
            self.failures.append(now); return False
    def adb(self,*args): return sp.run(['adb',*args],timeout=8,stdout=sp.PIPE,stderr=sp.STDOUT)
    def connect(self):
        if self.adb('-s',self.device,'get-state').stdout.strip()==b'device': return True
        self.adb('connect',self.device)
        return self.adb('-s',self.device,'get-state').stdout.strip()==b'device'
    def active(self):
        now=time.monotonic()
        with self.lock:
            self.leases={k:v for k,v in self.leases.items() if now-v<25}; return bool(self.leases)
    def lease(self, client, profile, audio=None):
        with self.lock:
            self.active()
            if ((profile and profile!=self.profile) or (audio and audio!=self.audio_mode)) and any(k!=client for k in self.leases): return False
            if client not in self.leases and len(self.leases)>=16: return False
            if profile: self.profile=profile
            if audio: self.audio_mode=audio
            self.leases[client]=time.monotonic(); return True
    def status(self):
        with self.lock:
            ready=bool(self.generation and self.generation_config==(self.profile,self.audio_mode) and (ROOT/self.generation/'live.m3u8').is_file())
            return dict(state='live' if ready and self.state=='starting' else self.state, error=self.error, profile=self.profile, audio_mode=self.audio_mode, audio_actual=self.audio_actual, stream=f'/media/{self.generation}/live.m3u8' if ready else None)
    def worker(self):
        fallback=False; last_config=None; failures=0
        while not self.stop.is_set():
            if not self.active():
                with self.lock:
                    self.state='idle'; self.error=''; self.audio_actual=None
                fallback=False; last_config=None; failures=0
                self.stop.wait(.5); continue
            a=b=None; folder=None; fifo=None; retry=2
            with self.lock:
                profile=self.profile; mode=self.audio_mode; config=(profile,mode)
                if config!=last_config: fallback=False; failures=0; last_config=config
                audio=mode!='off' and not fallback
                self.audio_actual='aac' if audio else 'off'
                self.state='starting'; self.error='No se pudo iniciar AAC. Se transmite solo vídeo.' if fallback else ''
                generation=secrets.token_hex(8)
            if not self.capture_lock.acquire(blocking=False):
                self.stop.wait(.5); continue
            try:
                if not self.connect():
                    retry=8; raise RuntimeError('ADB no autorizado o Shield desconectada')
                folder=ROOT/generation; folder.mkdir(mode=0o700); fifo=folder/'stream.mkv'; os.mkfifo(fifo,0o600)
                with self.lock: self.generation=generation; self.generation_config=config
                b=sp.Popen(ffmpeg_command(fifo,folder,audio)); a=sp.Popen(scrcpy_command(self.device,profile,fifo,audio,duplicate=mode=='dup'))
                print(f'Capture: start profile={profile} audio={self.audio_actual}',flush=True)
                started=time.monotonic(); last_progress=started; previous=None
                while not self.stop.wait(.5) and self.active() and (self.profile,self.audio_mode)==config:
                    if a.poll() is not None or b.poll() is not None:
                        if previous is None and audio and mode in ('auto','dup'): fallback=True
                        raise RuntimeError(f'Captura interrumpida (scrcpy={a.poll()}, ffmpeg={b.poll()}); consulta docker logs')
                    playlist=folder/'live.m3u8'
                    try: current=playlist.stat().st_mtime_ns
                    except FileNotFoundError: current=None
                    if current!=previous:
                        previous=current; last_progress=time.monotonic(); failures=0
                    if previous is None and audio and mode in ('auto','dup') and time.monotonic()-started>18:
                        fallback=True
                        raise RuntimeError('AAC no generó segmentos en 18 s; reintentando solo vídeo')
                    if time.monotonic()-last_progress>60:
                        raise RuntimeError('Sin segmentos nuevos durante 60 s; mueve la pantalla o consulta docker logs')
            except (OSError,RuntimeError,sp.TimeoutExpired) as e:
                failures+=1
                print('Capture:',str(e),flush=True)
                with self.lock: self.state='retrying'; self.error=str(e)
                if not fallback: retry=max(retry,min(15,2*failures))
            finally:
                terminate(a); terminate(b)
                with self.lock: self.generation=None; self.generation_config=None
                try:
                    if folder and folder.exists():
                        for f in folder.iterdir(): f.unlink(missing_ok=True)
                        folder.rmdir()
                finally: self.capture_lock.release()
            self.stop.wait(retry)

class Handler(BaseHTTPRequestHandler):
    server_version='ShieldHub'; sys_version=''; protocol_version='HTTP/1.0'
    def setup(self): super().setup(); self.connection.settimeout(12)
    @property
    def hub(self): return self.server.hub
    def log_message(self,*args): pass
    def reply(self,status,data=b'',kind='text/plain; charset=utf-8',extra=None):
        try:
            self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; connect-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if extra: self.send_header(*extra)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError, ssl.SSLZeroReturnError, TimeoutError):
            # A client may abandon an HLS segment or playlist mid-response.
            # Never retry on a broken TLS stream or suppress unrelated SSL errors.
            self.close_connection=True

    def json(self,status,obj): return self.reply(status,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
    def authorized(self):
        if hmac.compare_digest(self.headers.get('Authorization','').encode(),self.hub.auth.encode()): return True
        if self.hub.auth_limited():
            self.reply(429,b'Too many failed attempts',extra=('Retry-After','60')); return False
        self.reply(401,b'Authentication required',extra=('WWW-Authenticate','Basic realm="Shield Hub", charset="UTF-8"')); return False
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health': return self.reply(200,b'ok')
        if not self.authorized(): return
        static={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript'),'/direct.js':('direct.js','application/javascript'),'/style.css':('style.css','text/css'),'/hls.min.js':('hls.min.js','application/javascript'),'/icon.svg':('icon.svg','image/svg+xml'),'/manifest.webmanifest':('manifest.webmanifest','application/manifest+json'),'/sw.js':('sw.js','application/javascript')}
        if path in static:
            file,kind=static[path]
            try: return self.reply(200,(STATIC/file).read_bytes(),kind)
            except FileNotFoundError: return self.reply(404)
        if path=='/api/status': return self.json(200,self.hub.status())
        m=re.fullmatch(r'/media/([0-9a-f]{16})/(live\.m3u8|seg\d{9}\.ts)',path)
        if m and m[1]==self.hub.generation:
            try: data=(ROOT/m[1]/m[2]).read_bytes()
            except FileNotFoundError: return self.reply(404)
            return self.reply(200,data,'application/vnd.apple.mpegurl' if m[2].endswith('m3u8') else 'video/mp2t')
        self.reply(404)
    def do_POST(self):
        if not self.authorized(): return
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1: return self.reply(400)
        if self.headers.get('Origin')!=self.hub.origin or self.headers.get('X-Shield-Control')!='1': return self.reply(403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<=length<=512: return self.reply(413)
            body=json.loads(self.rfile.read(length) or b'{}')
            if not isinstance(body,dict): return self.reply(400)
        except (ValueError,TypeError): return self.reply(400)
        if self.path=='/api/direct':
            profile=body.get('profile'); mode=body.get('audio')
            if not isinstance(profile,str) or profile not in PROFILES or not isinstance(mode,str) or mode not in AUDIO_MODES: return self.reply(400)
            if self.hub.active() or not self.hub.capture_lock.acquire(blocking=False): return self.json(409,{'error':'Otra captura está activa. Detén la sesión anterior.'})
            return self.direct_stream(profile,mode)
        if self.path in ('/api/lease','/api/stop'):
            client=body.get('client'); profile=body.get('profile'); audio=body.get('audio')
            if not isinstance(client,str) or not re.fullmatch('[a-f0-9]{32}',client) or (profile is not None and (not isinstance(profile,str) or profile not in PROFILES)) or (audio is not None and (not isinstance(audio,str) or audio not in AUDIO_MODES)): return self.reply(400)
            if self.path=='/api/stop':
                with self.hub.lock: self.hub.leases.pop(client,None)
            elif not self.hub.lease(client,profile,audio): return self.json(409,{'error':'Otro cliente está usando una calidad o modo de audio distinto'})
            return self.json(200,self.hub.status())
        if self.path=='/api/key':
            key=body.get('key'); long=body.get('long',False)
            if not isinstance(key,str) or key not in KEYS or not isinstance(long,bool): return self.reply(400)
            if not self.hub.control.acquire(blocking=False): return self.reply(429)
            try:
                if time.monotonic()-self.hub.lastkey<.12: return self.reply(429)
                self.hub.lastkey=time.monotonic()
                if not self.hub.connect(): return self.json(503,{'error':'ADB no autorizado o desconectado'})
                args=['-s',self.hub.device,'shell','input','keyevent']+(['--longpress'] if long else [])+[str(KEYS[key])]
                result=self.hub.adb(*args); return self.json(200 if result.returncode==0 else 503,{'ok':result.returncode==0})
            except (OSError,sp.TimeoutExpired): return self.reply(503)
            finally: self.hub.control.release()
        self.reply(404)

    def stream_allowed(self): return True

    def direct_stream(self,profile,mode):
        capture=direct.DirectCapture(self.hub,PROFILES[profile],mode)
        try:
            # HTTP/1.0 body delimited by connection close; no media buffering.
            self.close_connection=True
            self.connection.settimeout(3)
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Cache-Control','no-store, no-transform')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Connection','close')
            self.end_headers()
            try:
                capture.start()
            except (OSError,RuntimeError,sp.TimeoutExpired) as e:
                self.wfile.write(direct.pack(direct.ERROR,0,str(e).encode()[:300]))
                return
            next_auth=0
            while not capture.stop.is_set() and not self.hub.stop.is_set():
                now=time.monotonic()
                if now>=next_auth:
                    if not self.stream_allowed(): break
                    next_auth=now+1
                try: kind,ts,data=capture.q.get(timeout=1)
                except direct.queue.Empty:
                    if capture.proc.poll() is not None: break
                    kind,ts,data=direct.HEARTBEAT,0,b''
                self.wfile.write(direct.pack(kind,ts,data))
                if kind==direct.ERROR: break
        except (BrokenPipeError,ConnectionResetError,ssl.SSLEOFError,ssl.SSLZeroReturnError,TimeoutError): pass
        finally:
            try: capture.close()
            finally: self.hub.capture_lock.release()

class BoundedServer(ThreadingHTTPServer):
    slots=threading.BoundedSemaphore(24)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False): self.shutdown_request(request); return
        try: super().process_request(request,address)
        except BaseException: self.slots.release(); raise
    def process_request_thread(self,request,address):
        try:
            request.settimeout(8)
            try: secured=self.tls_context.wrap_socket(request,server_side=True)
            except OSError:
                self.shutdown_request(request); return
            super().process_request_thread(secured,address)
        finally: self.slots.release()

if __name__=='__main__':
    hub=Hub(os.environ['SHIELD'],os.environ['PUBLIC_ORIGIN'],Path('/run/shield-password').read_text().strip())
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain('/run/shield-tls/server.crt','/run/shield-tls/server.key')
    server=BoundedServer(('0.0.0.0',8097),Handler); server.hub=hub; server.tls_context=tls
    thread=threading.Thread(target=hub.worker); thread.start()
    def shutdown(*_): hub.stop.set(); threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown); signal.signal(signal.SIGINT,shutdown)
    try: server.serve_forever()
    finally: hub.stop.set(); thread.join(timeout=20); server.server_close()
