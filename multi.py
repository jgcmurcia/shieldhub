"""Cookie-authenticated LAN gateway; no HTTP Basic fallback in production."""
import collections
import hashlib
import json
import os
import re
import secrets
import signal
import sqlite3
import ssl
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
import accounts
import app

COOKIE='__Host-shieldhub'
STATIC_PUBLIC={'/login.js':('login.js','application/javascript'),
               '/style.css':('style.css','text/css'),'/icon.svg':('icon.svg','image/svg+xml')}

class MultiHub(app.Hub):
    def __init__(self,device,origin,store):
        super().__init__(device,origin,secrets.token_hex(32))
        self.store=store
        self.arbiter=threading.RLock()
        self.kdf=threading.BoundedSemaphore(2)
        self.attempts=collections.deque()
        self.attempt_lock=threading.Lock()
        self.hls_owner=None
        self.hls_client=None
    def permit_attempt(self):
        now=time.monotonic()
        with self.attempt_lock:
            while self.attempts and now-self.attempts[0]>60:self.attempts.popleft()
            if len(self.attempts)>=12:return False
            self.attempts.append(now)
            return True

class MultiHandler(app.Handler):
    def token(self):
        cookies=self.headers.get_all('Cookie',[])
        matches=[p.strip().partition('=')[2] for h in cookies for p in h.split(';')
                 if p.strip().partition('=')[0]==COOKIE]
        return matches[0] if len(matches)==1 else ''
    def actor(self,touch=False):
        return self.hub.store.session(self.token(),touch=touch)
    def authorized(self):
        # Base GET routes also use cookie authentication.
        if self.actor():return True
        self.json(401,{'error':'Sesión no válida'})
        return False
    def cookie(self,token=''):
        return ('Set-Cookie',COOKIE+'='+token+'; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age='+str(accounts.TOKEN_TTL if token else 0))
    def json_cookie(self,status,obj,token=''):
        return self.reply(status,json.dumps(obj,ensure_ascii=False).encode(),
                          'application/json; charset=utf-8',self.cookie(token))
    def error(self,status,message):
        return self.json(status,{'error':message})
    def static_file(self,file,kind):
        try:return self.reply(200,(app.STATIC/file).read_bytes(),kind)
        except FileNotFoundError:return self.reply(404)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/health':return self.reply(200,b'ok')
        if path in STATIC_PUBLIC:return self.static_file(*STATIC_PUBLIC[path])
        user=self.actor()
        if path=='/':
            return self.static_file('index.html' if user else 'login.html','text/html; charset=utf-8')
        if not user:return self.error(401,'Inicia sesión')
        if path=='/account.js':return self.static_file('account.js','application/javascript')
        if path=='/api/me':
            with self.hub.arbiter:
                # A read-only status call does not refresh control presence.
                controller=self.hub.store.controller()
                return self.json(200,{'user':user,'controller':controller and {'id':controller['id'],'name':controller['name'],'priority':controller['priority']},
                    'controls':{p:self.hub.store.can_control(self.token(),p) for p in ('control','wake','power','quality')}})
        if path=='/api/users':
            try:return self.json(200,{'users':self.hub.store.list_users(self.token()),'roles':{r:sorted(accounts.CEILINGS[r]) for r in accounts.ROLES if accounts.ROLES[r]<user['priority']},'defaults':{r:sorted(accounts.DEFAULTS[r]) for r in accounts.ROLES}})
            except PermissionError:return self.error(403,'Sin permiso')
        if path=='/api/sessions':
            try:return self.json(200,{'sessions':self.hub.store.sessions(self.token())})
            except PermissionError:return self.error(401,'Sesión no válida')
        if path=='/api/status' or path.startswith('/media/'):
            # No HLS audio leakage to view-only accounts. HLS belongs to one session.
            with self.hub.arbiter:
                if not {'view','audio'}<=set(user['permissions']) or self.hub.hls_owner!=self.token_id() or not self.hub.active():
                    return self.error(403,'Sin acceso a esta captura')
                return super().do_GET()
        return super().do_GET()
    def token_id(self):
        return accounts.token_hash(self.token()).hex()
    def body(self):
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:
            raise ValueError('Invalid length')
        if self.headers.get_content_type()!='application/json':raise ValueError('JSON required')
        n=int(self.headers['Content-Length'])
        if not 0<=n<=4096:raise ValueError('Invalid length')
        b=json.loads(self.rfile.read(n))
        if not isinstance(b,dict):raise ValueError('Invalid JSON')
        return b
    def permissions(self,b):
        p=b.get('permissions')
        if not isinstance(p,list) or len(p)>len(accounts.PERMISSIONS) or any(not isinstance(x,str) or x not in accounts.PERMISSIONS for x in p):
            raise ValueError('Invalid permissions')
        return p
    def do_POST(self):
        if self.headers.get('Origin')!=self.hub.origin or self.headers.get('X-Shield-Control')!='1':
            return self.error(403,'Origen no autorizado')
        try:b=self.body()
        except (ValueError,TypeError,UnicodeError):return self.error(400,'Petición inválida')
        if self.path=='/api/login':
            if not self.hub.permit_attempt() or not self.hub.kdf.acquire(False):
                return self.error(429,'Demasiados intentos; vuelve a intentarlo en un minuto')
            try:
                # Serialize presence-changing login and control dispatch.
                with self.hub.arbiter:
                    token=self.hub.store.login(b.get('name'),b.get('password'))
                    if not token:return self.error(401,'Usuario o contraseña incorrectos')
                    self.hub.store.logout(self.token())
                    return self.json_cookie(200,{'ok':True},token)
            finally:self.hub.kdf.release()
        if not self.actor():return self.error(401,'Inicia sesión')
        capture=None
        try:
            with self.hub.arbiter:
                user=self.actor()
                if not user:return self.error(401,'Inicia sesión')
                token=self.token()
                perms=set(user['permissions'])
                if self.path=='/api/presence':
                    self.actor(touch=True)
                    return self.json(200,{'ok':True})
                if self.path=='/api/logout':
                    self.hub.store.logout(token)
                    self.drop_hls(token)
                    return self.json_cookie(200,{'ok':True})
                if self.path=='/api/users/create':
                    if 'manage_users' not in perms:raise PermissionError()
                    if not self.hub.kdf.acquire(False):return self.error(429,'Intenta de nuevo')
                    try:self.hub.store.create_user(token,b.get('name'),b.get('password'),b.get('role'),self.permissions(b))
                    finally:self.hub.kdf.release()
                    return self.json(201,{'ok':True})
                if self.path=='/api/users/edit':
                    self.hub.store.edit_user(token,b.get('id'),b.get('role'),self.permissions(b),b.get('enabled'))
                    return self.json(200,{'ok':True})
                if self.path=='/api/users/revoke':
                    self.hub.store.revoke_user(token,b.get('id'))
                    return self.json(200,{'ok':True})
                if self.path=='/api/password':
                    if not self.hub.permit_attempt() or not self.hub.kdf.acquire(False):return self.error(429,'Intenta de nuevo')
                    try:self.hub.store.change_password(token,b.get('old'),b.get('new'))
                    finally:self.hub.kdf.release()
                    self.drop_hls(token)
                    return self.json_cookie(200,{'ok':True})
                if self.path=='/api/key':
                    key=b.get('key'); long=b.get('long',False)
                    if not isinstance(key,str) or key not in app.KEYS or type(long) is not bool:return self.error(400,'Tecla inválida')
                    permission='wake' if key=='wake' else 'power' if key in ('power','sleep') else 'control'
                    self.actor(touch=True)
                    if not self.hub.store.can_control(token,permission):return self.error(403,'Mando reservado al usuario prioritario')
                    if not self.hub.control.acquire(False):return self.reply(429)
                    try:
                        if time.monotonic()-self.hub.lastkey<.12:return self.reply(429)
                        self.hub.lastkey=time.monotonic()
                        if not self.hub.connect():return self.error(503,'ADB no autorizado o desconectado')
                        args=['-s',self.hub.device,'shell','input','keyevent']+(['--longpress'] if long else [])+[str(app.KEYS[key])]
                        result=self.hub.adb(*args)
                        return self.json(200 if result.returncode==0 else 503,{'ok':result.returncode==0})
                    finally:self.hub.control.release()
                if self.path=='/api/direct':
                    profile=b.get('profile'); mode=b.get('audio')
                    if not isinstance(profile,str) or profile not in app.PROFILES or not isinstance(mode,str) or mode not in app.AUDIO_MODES:return self.reply(400)
                    if 'view' not in perms or (mode!='off' and 'audio' not in perms):raise PermissionError()
                    # Non-controller may start a capture at the default profile, not change global quality.
                    if profile!='1080-60' and not self.hub.store.can_control(token,'quality'):raise PermissionError()
                    if self.hub.active() or not self.hub.capture_lock.acquire(False):return self.error(409,'Otra captura está activa')
                    self.direct_token=token
                    self.direct_audio=mode!='off'
                    capture=(profile,mode)
                elif self.path in ('/api/lease','/api/stop'):
                    return self.hls(b,user)
                else:return self.reply(404)
        except PermissionError:return self.error(403,'Sin permiso')
        except (ValueError,TypeError,sqlite3.IntegrityError):return self.error(400,'Datos inválidos o usuario existente')
        except (OSError,app.sp.TimeoutExpired):return self.error(503,'Operación no disponible')
        if capture:
            # Release arbiter before streaming. Base direct loop revalidates periodically.
            return self.direct_stream(*capture)
    def drop_hls(self,token):
        if token and self.hub.hls_owner==accounts.token_hash(token).hex():
            with self.hub.lock:
                self.hub.leases.pop(self.hub.hls_client,None)
                self.hub.hls_owner=None
                self.hub.hls_client=None
    def hls(self,b,user):
        if not {'view','audio'}<=set(user['permissions']):raise PermissionError()
        client=b.get('client');profile=b.get('profile');mode=b.get('audio')
        if not isinstance(client,str) or not re.fullmatch('[a-f0-9]{32}',client) or (profile is not None and (not isinstance(profile,str) or profile not in app.PROFILES)) or (mode is not None and (not isinstance(mode,str) or mode not in app.AUDIO_MODES)):return self.reply(400)
        owner=self.token_id()
        namespaced=hashlib.sha256((owner+client).encode()).hexdigest()
        with self.hub.lock:
            busy=self.hub.active()
            if self.path=='/api/stop':
                if self.hub.hls_owner==owner and self.hub.hls_client==namespaced:self.drop_hls(self.token())
                return self.json(200,{'ok':True})
            if busy and (self.hub.hls_owner!=owner or self.hub.hls_client!=namespaced):return self.error(409,'Otra captura está activa')
            if not busy:
                if not self.hub.capture_lock.acquire(False):return self.error(409,'Otra captura está activa')
                self.hub.capture_lock.release()
                profile=profile or '1080-60'
                mode=mode or 'off'
            if (not busy and profile!='1080-60' or busy and (profile and profile!=self.hub.profile or mode and mode!=self.hub.audio_mode)) and not self.hub.store.can_control(self.token(),'quality'):
                raise PermissionError()
            if not self.hub.lease(namespaced,profile,mode):return self.error(409,'Otra captura está activa')
            self.hub.hls_owner=owner;self.hub.hls_client=namespaced
            return self.json(200,self.hub.status())
    def stream_allowed(self):
        user=self.hub.store.session(self.direct_token)
        return bool(user and 'view' in user['permissions'] and (not self.direct_audio or 'audio' in user['permissions']))

def main():
    os.umask(0o077)
    store=accounts.Store('/state')
    if not store.initialized():
        # Bootstrap once with the existing high-entropy password, never accept Basic auth.
        password=Path('/run/shield-password').read_text().strip()
        if len(password)<24:raise ValueError('Bootstrap password too short')
        store.bootstrap('shield',password)
    # Presence must be re-established after restart; sessions remain valid until expiry.
    with store.db() as c:c.execute('UPDATE sessions SET seen=0')
    hub=MultiHub(os.environ['SHIELD'],os.environ['PUBLIC_ORIGIN'],store)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain('/run/shield-tls/server.crt','/run/shield-tls/server.key')
    server=app.BoundedServer(('0.0.0.0',8097),MultiHandler);server.hub=hub;server.tls_context=tls
    worker=threading.Thread(target=hub.worker);worker.start()
    def shutdown(*_):hub.stop.set();threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown);signal.signal(signal.SIGINT,shutdown)
    try:server.serve_forever()
    finally:hub.stop.set();worker.join(timeout=20);server.server_close()
if __name__=='__main__':main()
