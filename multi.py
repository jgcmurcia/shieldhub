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
from urllib.parse import urlsplit, parse_qs
import accounts
import audio_routes
import app
import direct

COOKIE='__Host-shieldhub'
AUDIT_ROUTES={'/api/privacy':'privacy_on','/api/control/delegate':'delegate',
    '/api/control/reclaim':'reclaim','/api/viewers/kick':'viewer_kick',
    '/api/users/create':'user_create','/api/users/edit':'user_edit',
    '/api/users/revoke':'sessions_revoke','/api/password':'password_change',
    '/api/direct':'direct_start','/api/lease':'hls_start',
    '/api/totp/begin':'totp_enable','/api/totp/confirm':'totp_enable',
    '/api/totp/disable':'totp_disable','/api/totp/recovery':'recovery_rotate'}
STATIC_PUBLIC={'/login.js':('login.js','application/javascript'),
               '/style.css':('style.css','text/css'),'/icon.svg':('icon.svg','image/svg+xml')}

class MultiHub(app.Hub):
    def __init__(self,device,origin,store):
        super().__init__(device,origin,secrets.token_hex(32))
        self.store=store
        self.audio_mode='off'
        self.android_audio=audio_routes.AndroidAudio()
        self.arbiter=threading.RLock()
        self.kdf=threading.BoundedSemaphore(2)
        self.attempts=collections.deque()
        self.attempt_lock=threading.Lock()
        self.hls_clients={}  # namespaced lease -> session token; memory only
        self.shared=None
        self.direct_viewers={}  # opaque playback id -> (session token, capture, subscriber)
        self.private=store.private()
        self.delegation=None  # temporary, process-local, never persisted
        self.viewer_actors={}  # live playback ids -> authenticated account snapshot, never persisted
        self.audit_failed=False

    def audit_event(self,event,actor=None,target=None,outcome='ok',interval=0):
        # Account mutations are audited transactionally in Store. Live events
        # are best-effort so an audit I/O failure cannot prevent cleanup.
        try:self.store.audit_event(event,actor,target,outcome,interval)
        except sqlite3.Error:
            if not self.audit_failed:print('Audit: live event could not be written',flush=True)
            self.audit_failed=True

    def audit_start(self,viewer_id,actor,transport):
        self.viewer_actors[viewer_id]=actor
        self.audit_event(transport+'_start',actor)

    def audit_stop(self,viewer_id,transport):
        actor=self.viewer_actors.pop(viewer_id,None)
        if actor:self.audit_event(transport+'_stop',actor)

    def leave_hls(self,viewer_id):
        # Caller holds lock, as with all HLS lease mutations.
        self.hls_clients.pop(viewer_id,None)
        self.leases.pop(viewer_id,None)
        self.audit_stop(viewer_id,'hls')

    def visible(self,user):
        return bool(user and 'view' in user['permissions'] and (not self.private or user['role']=='owner'))

    def policy(self,token):
        # Caller holds arbiter: presence/account mutations and ADB dispatch serialize.
        user,present,digests=self.store.control_snapshot(token)
        natural=present[0] if present else None
        if self.private and natural and natural['role']!='owner':natural=None
        grant=self.delegation
        if grant and (self.private or time.monotonic()>=grant['until'] or
                      not natural or natural['id']!=grant['from_id'] or
                      grant['from_digest'] not in digests.get(grant['from_id'],set()) or
                      not grant['to_digests'] & digests.get(grant['to_id'],set())):
            self.delegation=grant=None
        if grant:grant['to_digests'].intersection_update(digests.get(grant['to_id'],set()))
        effective=next((u for u in present if grant and u['id']==grant['to_id']),natural)
        own_id=user['id'] if user else None
        perms=set(user['permissions']) if user else set()
        digest=accounts.token_hash(token) if user else None
        own_natural=bool(natural and natural['id']==own_id)
        control=bool(effective and effective['id']==own_id and 'control' in perms)
        if grant:
            control=control and digest in grant['to_digests'] and digest in digests.get(own_id,set())
        controls={'control':control,**{p:own_natural and p in perms for p in ('wake','power','quality')}}
        can_delegate=bool(not self.private and own_natural and digest in digests.get(own_id,set()))
        targets=[u for u in present if can_delegate and u['id']!=own_id and u['priority']<=user['priority']]
        can_reclaim=bool(grant and user and (user['role']=='owner' or own_id in (grant['from_id'],grant['to_id'])))
        return user,natural,effective,controls,targets,can_reclaim,digests

    def can_control(self,token,permission):
        return bool(self.policy(token)[3].get(permission,False))

    def delegate(self,token,target_id,minutes):
        if type(target_id) is not int or type(minutes) is not int or minutes not in (5,15,30,60):
            raise ValueError('Invalid delegation')
        user,natural,_,_,targets,_,digests=self.policy(token)
        if not user or target_id not in {u['id'] for u in targets}:raise PermissionError()
        self.delegation={'from_id':natural['id'],'from_digest':accounts.token_hash(token),
            'to_id':target_id,'to_digests':set(digests[target_id]),'until':time.monotonic()+minutes*60}
        self.audit_event('delegate',user,next(u['name'] for u in targets if u['id']==target_id))

    def reclaim(self,token):
        user,_,_,_,_,allowed,_=self.policy(token)
        if self.delegation and not allowed:raise PermissionError()
        if self.delegation:self.audit_event('reclaim',user)
        self.delegation=None

    def set_private(self,token,enabled):
        # Stop and invalidate every generation on BOTH transitions: a cached
        # keyframe/segment produced in private mode must never become public.
        with self.lock:
            self.store.set_private(token,enabled)
            if self.private==enabled:return
            self.private=enabled
            self.delegation=None
            self.generation=None
            self.generation_config=None
            for viewer_id in tuple(self.hls_clients):self.leave_hls(viewer_id)
            self.leases.clear()
            for viewer_id in tuple(self.direct_viewers):
                self.leave_direct(viewer_id)
            if self.shared:self.shared.stop.set()

    @staticmethod
    def may_manage_viewer(actor,target):
        return actor['id']==target['id'] or ('manage_users' in actor['permissions'] and actor['priority']>target['priority'])

    def viewer_rows(self,token,actor):
        with self.lock:
            self.active()
            rows=[]
            for viewer_id,(t,capture,sub) in tuple(self.direct_viewers.items()):
                if sub.closed.is_set() or capture.stop.is_set():
                    self.leave_direct(viewer_id)
                    continue
                target=self.store.session(t)
                if self.visible(target) and self.may_manage_viewer(actor,target):
                    rows.append({'id':viewer_id,'name':target['name'],'role':target['role'],
                        'transport':'direct','audio':sub.audio,'own':target['id']==actor['id']})
            for viewer_id,t in self.hls_clients.items():
                target=self.store.session(t)
                if self.visible(target) and self.may_manage_viewer(actor,target):
                    rows.append({'id':viewer_id,'name':target['name'],'role':target['role'],
                        'transport':'hls','audio':self.audio_mode!='off','own':target['id']==actor['id']})
            return rows

    def kick(self,token,actor,viewer_id):
        if not isinstance(viewer_id,str) or not re.fullmatch('[a-f0-9]{64}',viewer_id):raise ValueError()
        with self.lock:
            row=next((r for r in self.viewer_rows(token,actor) if r['id']==viewer_id),None)
            if not row:raise PermissionError()
            if viewer_id in self.direct_viewers:self.leave_direct(viewer_id)
            else:self.leave_hls(viewer_id)
            self.audit_event('viewer_kick',actor,row['name'])

    def leave_direct(self,viewer_id):
        with self.lock:
            item=self.direct_viewers.pop(viewer_id,None)
            if item:
                _,capture,sub=item
                capture.unsubscribe(sub)
                self.audit_stop(viewer_id,'direct')

    def active(self):
        with self.lock:
            super().active()
            required={'view'} if self.audio_mode=='off' else {'view','audio'}
            for key,token in tuple(self.hls_clients.items()):
                try: user=self.store.session(token) if key in self.leases else None
                except sqlite3.Error: user=None
                if not self.visible(user) or not required<=set(user['permissions']):
                    self.leave_hls(key)
            return bool(self.leases)

    def capture_status(self):
        with self.lock:
            if self.shared and self.shared.count():
                return {'transport':'direct','profile':self.shared.profile_name,
                        'audio':self.shared.mode,'viewers':self.shared.count()}
            if self.active():
                return {'transport':'hls','profile':self.profile,'audio':self.audio_mode,
                        'viewers':len(self.leases)}
            return None

    def join_direct(self,profile,mode,can_quality,token):
        with self.lock:
            if self.shared:
                sub=self.shared.subscribe(mode!='off' and self.shared.mode!='off')
                if not sub: return None
                viewer_id=secrets.token_hex(32)
                self.direct_viewers[viewer_id]=(token,self.shared,sub)
                return self.shared,sub,viewer_id
            if profile!='1080-60' and not can_quality: raise PermissionError()
            if self.active() or not self.capture_lock.acquire(False): return None
            capture=None
            try:
                capture=direct.SharedCapture(self,app.PROFILES[profile],mode)
                capture.profile_name=profile
                sub=capture.subscribe(mode!='off')
                self.shared=capture
                threading.Thread(target=capture.serve,daemon=True).start()
                viewer_id=secrets.token_hex(32)
                self.direct_viewers[viewer_id]=(token,capture,sub)
                return capture,sub,viewer_id
            except BaseException:
                self.shared=None
                self.capture_lock.release()
                raise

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
        if path=='/audio.js':return self.static_file('audio.js','application/javascript')
        if path=='/account.js':return self.static_file('account.js','application/javascript')
        if path=='/api/me':
            with self.hub.arbiter:
                user,natural,controller,controls,targets,can_reclaim,_=self.hub.policy(self.token())
                if not user:return self.error(401,'Inicia sesión')
                grant=self.hub.delegation
                brief=lambda u: {'id':u['id'],'name':u['name'],'priority':u['priority']} if u else None
                view_allowed=self.hub.visible(user)
                if self.hub.private and user['role']!='owner':natural=controller=None
                return self.json(200,{'user':user,'controller':brief(controller),'natural_controller':brief(natural),
                    'controls':controls,'view_allowed':view_allowed,'private':self.hub.private,
                    'can_privacy':user['role']=='owner' and 'security' in user['permissions'],
                    'delegation':{'seconds':max(0,int(grant['until']-time.monotonic())),
                        'from':brief(natural),'to':brief(controller)} if grant else None,
                    'delegation_targets':[brief(u) for u in targets],'can_reclaim':can_reclaim,
                    'capture':self.hub.capture_status() if view_allowed else None})
        if path=='/api/viewers':
            with self.hub.arbiter:
                user=self.actor()
                if not user:return self.error(401,'Inicia sesión')
                return self.json(200,{'viewers':self.hub.viewer_rows(self.token(),user)})
        if path=='/api/users':
            try:return self.json(200,{'users':self.hub.store.list_users(self.token()),'roles':{r:sorted(accounts.CEILINGS[r]) for r in accounts.ROLES if accounts.ROLES[r]<user['priority']},'defaults':{r:sorted(accounts.DEFAULTS[r]) for r in accounts.ROLES}})
            except PermissionError:return self.error(403,'Sin permiso')
        if path=='/api/audit':
            try:
                query=urlsplit(self.path).query
                if len(query)>256:raise ValueError()
                values=parse_qs(query,strict_parsing=True,max_num_fields=3,keep_blank_values=True)
                if any(k not in {'event','outcome','before'} or len(v)!=1 for k,v in values.items()):raise ValueError()
                before=values.get('before',[None])[0]
                if before is not None and not re.fullmatch(r'[1-9][0-9]{0,18}',before):raise ValueError()
                data=self.hub.store.audit(self.token(),values.get('event',[None])[0],
                    values.get('outcome',[None])[0],int(before) if before else None)
                if data['scope']=='all':data['warning']=self.hub.audit_failed
                return self.json(200,data)
            except ValueError:return self.error(400,'Filtro inválido')
            except PermissionError:return self.error(401,'Sesión no válida')
            except sqlite3.Error:return self.error(503,'Historial no disponible')
        if path=='/api/totp':
            try:return self.json(200,self.hub.store.factor_status(self.token()))
            except PermissionError:return self.error(401,'Sesión no válida')
            except sqlite3.Error:return self.error(503,'Operación no disponible')
        if path=='/api/sessions':
            try:return self.json(200,{'sessions':self.hub.store.sessions(self.token())})
            except PermissionError:return self.error(401,'Sesión no válida')
        if path=='/api/status' or path.startswith('/media/'):
            return self.hls_media(path)
        return super().do_GET()

    def hls_media(self,path):
        # Authorize each read, including the generation's actual configuration.
        # Do not hold global locks while writing to a slow client.
        with self.hub.arbiter,self.hub.lock:
            user=self.actor()
            active=self.hub.active()
            required={'view'} if self.hub.audio_mode=='off' else {'view','audio'}
            if not self.hub.visible(user) or not active or not required<=set(user['permissions']):
                return self.error(403,'Sin acceso a esta captura')
            if path=='/api/status':
                viewer_id=next((key for key,token in self.hub.hls_clients.items() if token==self.token()),None)
                if not viewer_id:return self.error(403,'Sin acceso a esta captura')
                return self.json(200,self.hls_status(viewer_id))
            m=re.fullmatch(r'/media/([0-9a-f]{16})/([0-9a-f]{64})/(live\.m3u8|seg\d{9}\.ts)',path)
            if not m or self.hub.hls_clients.get(m[2])!=self.token():
                return self.error(403,'Sin acceso a esta reproducción')
            if m[1]!=self.hub.generation or self.hub.generation_config!=(self.hub.profile,self.hub.audio_mode):
                return self.reply(404)
            limit=65536 if m[3].endswith('m3u8') else 16*1024*1024
            try:
                with (app.ROOT/m[1]/m[3]).open('rb') as f:data=f.read(limit+1)
            except FileNotFoundError:return self.reply(404)
            if len(data)>limit:return self.reply(503)
        return self.reply(200,data,'application/vnd.apple.mpegurl' if m[3].endswith('m3u8') else 'video/mp2t')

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
                    self.hub.policy(self.token())
                    token=self.hub.store.login(b.get('name'),b.get('password'),code=b.get('code'))
                    if not token:return self.error(401,'Credenciales incorrectas o acceso temporalmente bloqueado')
                    self.hub.store.logout(self.token())
                    self.drop_session_viewers(self.token())
                    self.hub.policy(token)
                    return self.json_cookie(200,{'ok':True},token)
            except accounts.FactorRequired:return self.json(428,{'factor_required':True})
            except sqlite3.Error:return self.error(503,'Operación no disponible')
            finally:self.hub.kdf.release()
        if not self.actor():return self.error(401,'Inicia sesión')
        if self.path=='/api/audio/capabilities':
            user=self.actor()
            if not self.hub.visible(user) or 'audio' not in user['permissions']:return self.error(403,'Sin permiso')
            sdk=self.hub.android_audio.probe(self.hub)
            user=self.actor()
            if not self.hub.visible(user) or 'audio' not in user['permissions']:return self.error(403,'Sin permiso')
            return self.json(200,{'sdk':sdk,'duplicate':sdk is not None and sdk>=33})
        capture=None
        user=None
        try:
            with self.hub.arbiter:
                user=self.actor()
                if not user:return self.error(401,'Inicia sesión')
                token=self.token()
                perms=set(user['permissions'])
                # Expire grants BEFORE any heartbeat can make a stale session present again.
                self.hub.policy(token)
                if self.path=='/api/privacy':
                    self.hub.set_private(token,b.get('enabled'))
                    return self.json(200,{'ok':True,'private':self.hub.private})
                if self.path=='/api/control/delegate':
                    self.hub.delegate(token,b.get('id'),b.get('minutes'))
                    return self.json(200,{'ok':True})
                if self.path=='/api/control/reclaim':
                    self.hub.reclaim(token)
                    return self.json(200,{'ok':True})
                if self.path=='/api/viewers/kick':
                    self.hub.kick(token,user,b.get('id'))
                    return self.json(200,{'ok':True})
                if self.path=='/api/presence':
                    self.actor(touch=True)
                    return self.json(200,{'ok':True})
                if self.path=='/api/logout':
                    self.hub.store.logout(token)
                    self.drop_session_viewers(token)
                    self.hub.policy(token)
                    return self.json_cookie(200,{'ok':True})
                if self.path=='/api/users/create':
                    if 'manage_users' not in perms:raise PermissionError()
                    if not self.hub.kdf.acquire(False):return self.error(429,'Intenta de nuevo')
                    try:self.hub.store.create_user(token,b.get('name'),b.get('password'),b.get('role'),self.permissions(b))
                    finally:self.hub.kdf.release()
                    return self.json(201,{'ok':True})
                if self.path=='/api/users/edit':
                    self.hub.store.edit_user(token,b.get('id'),b.get('role'),self.permissions(b),b.get('enabled'))
                    self.hub.policy(token)
                    return self.json(200,{'ok':True})
                if self.path=='/api/users/revoke':
                    self.hub.store.revoke_user(token,b.get('id'))
                    self.hub.policy(token)
                    return self.json(200,{'ok':True})
                if self.path in ('/api/totp/begin','/api/totp/confirm','/api/totp/disable','/api/totp/recovery'):
                    if not self.hub.permit_attempt() or not self.hub.kdf.acquire(False):return self.error(429,'Intenta de nuevo')
                    try:
                        if self.path=='/api/totp/begin':data=self.hub.store.factor_begin(token,b.get('password'))
                        elif self.path=='/api/totp/confirm':data=self.hub.store.factor_confirm(token,b.get('code'))
                        else:data=self.hub.store.factor_manage(token,b.get('password'),b.get('code'),disable=self.path=='/api/totp/disable')
                    finally:self.hub.kdf.release()
                    self.hub.policy(token)
                    return self.json(200,data)
                if self.path=='/api/password':
                    if not self.hub.permit_attempt() or not self.hub.kdf.acquire(False):return self.error(429,'Intenta de nuevo')
                    try:self.hub.store.change_password(token,b.get('old'),b.get('new'),b.get('code'))
                    finally:self.hub.kdf.release()
                    self.drop_session_viewers(token)
                    self.hub.policy(token)
                    return self.json_cookie(200,{'ok':True})
                if self.path=='/api/key':
                    key=b.get('key'); long=b.get('long',False)
                    if not isinstance(key,str) or key not in app.KEYS or type(long) is not bool:return self.error(400,'Tecla inválida')
                    permission='wake' if key=='wake' else 'power' if key in ('power','sleep') else 'control'
                    self.actor(touch=True)
                    event=permission if permission in ('wake','power') else 'remote'
                    if not self.hub.can_control(token,permission):
                        self.hub.audit_event(event,user,outcome='denied',interval=60)
                        return self.error(403,'Mando reservado al usuario prioritario')
                    if not self.hub.control.acquire(False):return self.reply(429)
                    try:
                        if time.monotonic()-self.hub.lastkey<.12:return self.reply(429)
                        self.hub.lastkey=time.monotonic()
                        if not self.hub.connect():
                            self.hub.audit_event(event,user,outcome='error',interval=60)
                            return self.error(503,'ADB no autorizado o desconectado')
                        args=['-s',self.hub.device,'shell','input','keyevent']+(['--longpress'] if long else [])+[str(app.KEYS[key])]
                        result=self.hub.adb(*args)
                        self.hub.audit_event(event,user,outcome='ok' if result.returncode==0 else 'error',interval=60)
                        return self.json(200 if result.returncode==0 else 503,{'ok':result.returncode==0})
                    finally:self.hub.control.release()
                if self.path=='/api/direct':
                    profile=b.get('profile'); mode=b.get('audio','off')
                    if not isinstance(profile,str) or profile not in app.PROFILES or not isinstance(mode,str) or mode not in audio_routes.MODES:return self.reply(400)
                    if not self.hub.visible(user) or (mode!='off' and 'audio' not in perms):raise PermissionError()
                    self.direct_token=token
                    with self.hub.lock:
                        if self.hub.shared:
                            if mode!='off' and audio_routes.route(mode)!=audio_routes.route(self.hub.shared.mode):
                                return self.error(409,'Hay otro destino de audio activo. Actualiza el directo.')
                        else:
                            error=audio_routes.start_error(mode,b.get('web_confirmed'),self.hub.android_audio.current())
                            if error:return self.error(409,error)
                        capture=self.hub.join_direct(profile,mode,self.hub.can_control(token,'quality'),token)
                        if not capture:return self.error(409,'Captura ocupada, cerrándose o límite de espectadores. Usa el motor activo.')
                        self.hub.audit_start(capture[2],user,'direct')
                        self.direct_audio=capture[1].audio
                elif self.path in ('/api/lease','/api/stop'):
                    return self.hls(b,user)
                else:return self.reply(404)
        except PermissionError:
            event=AUDIT_ROUTES.get(self.path)
            if self.path=='/api/privacy' and b.get('enabled') is False:event='privacy_off'
            if user and event:self.hub.audit_event(event,user,outcome='denied',interval=60)
            return self.error(403,'Sin permiso')
        except (ValueError,TypeError,sqlite3.IntegrityError):return self.error(400,'Datos inválidos o usuario existente')
        except (OSError,app.sp.TimeoutExpired,sqlite3.Error):return self.error(503,'Operación no disponible')
        if capture:
            # Release arbiter before streaming. Base direct loop revalidates periodically.
            return self.shared_stream(*capture)
    def drop_session_viewers(self,token):
        with self.hub.lock:
            for viewer_id,(t,_,_) in tuple(self.hub.direct_viewers.items()):
                if t==token:self.hub.leave_direct(viewer_id)
            for key,value in tuple(self.hub.hls_clients.items()):
                if value==token:
                    self.hub.leave_hls(key)

    def hls_status(self,viewer_id):
        status=self.hub.status()
        if status['stream']:
            status['stream']=status['stream'].replace('/live.m3u8','/'+viewer_id+'/live.m3u8')
        return {**status,'viewers':len(self.hub.leases)}

    def hls(self,b,user):
        client=b.get('client');profile=b.get('profile');mode=b.get('audio'); start=b.get('start',False)
        if not isinstance(client,str) or not re.fullmatch('[a-f0-9]{32}',client) or (profile is not None and (not isinstance(profile,str) or profile not in app.PROFILES)) or (mode is not None and (not isinstance(mode,str) or mode not in audio_routes.MODES)):return self.reply(400)
        if type(start) is not bool:return self.reply(400)
        namespaced=hashlib.sha256((self.token_id()+client).encode()).hexdigest()
        with self.hub.lock:
            busy=self.hub.active()
            existing=namespaced in self.hub.leases
            if self.path=='/api/stop':
                self.hub.leave_hls(namespaced)
                return self.json(200,{'ok':True})
            perms=set(user['permissions'])
            if not self.hub.visible(user) or (mode and mode!='off' and 'audio' not in perms):raise PermissionError()
            if not existing and not start:return self.error(409,'Visualización finalizada. Pulsa Ver en directo para volver a entrar.')
            if not busy:
                if not self.hub.capture_lock.acquire(False):return self.error(409,'Otra captura está activa o cerrándose. Usa el motor activo.')
                self.hub.capture_lock.release()
                profile=profile or '1080-60'
                mode=mode or 'off'
            elif not existing:
                # A new viewer adopts the existing profile, not their local preference.
                if len(self.hub.leases)>=direct.MAX_VIEWERS:return self.error(409,'Límite de espectadores')
                if self.hub.audio_mode!='off' and 'audio' not in perms:raise PermissionError()
                if audio_routes.route(mode or 'off')!=audio_routes.route(self.hub.audio_mode):
                    return self.error(409,'Selecciona el mismo destino de audio que la captura HLS activa.')
                profile=self.hub.profile;mode=self.hub.audio_mode
            else:
                profile=profile or self.hub.profile
                mode=mode or self.hub.audio_mode
            if mode!='off' and 'audio' not in perms:raise PermissionError()
            change=(profile!=self.hub.profile or mode!=self.hub.audio_mode)
            if (not busy and profile!='1080-60' or existing and change) and not self.hub.can_control(self.token(),'quality'):
                raise PermissionError()
            if not busy or (existing and mode!=self.hub.audio_mode):
                error=audio_routes.start_error(mode,b.get('web_confirmed'),self.hub.android_audio.current())
                if error:return self.error(409,error)
            if not self.hub.lease(namespaced,profile,mode):
                return self.error(409,'La configuración se mantiene mientras otros espectadores están conectados.')
            self.hub.hls_clients[namespaced]=self.token()
            if namespaced not in self.hub.viewer_actors:self.hub.audit_start(namespaced,user,'hls')
            return self.json(200,self.hls_status(namespaced))

    def stream_allowed(self):
        try:user=self.hub.store.session(self.direct_token)
        except sqlite3.Error:return False
        return bool(self.hub.visible(user) and (not self.direct_audio or 'audio' in user['permissions']))

    def shared_stream(self,capture,sub,viewer_id):
        try:
            if sub.closed.is_set() or not self.stream_allowed():return self.error(403,'Sin permiso')
            self.close_connection=True
            self.connection.settimeout(3)
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Cache-Control','no-store, no-transform')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('X-Shield-Profile',capture.profile_name)
            self.send_header('X-Shield-Audio',capture.mode if sub.audio else 'off')
            self.send_header('Connection','close')
            self.end_headers()
            next_auth=0
            while not sub.closed.is_set() and not self.hub.stop.is_set():
                now=time.monotonic()
                if now>=next_auth:
                    if not self.stream_allowed():break
                    next_auth=now+1
                try:kind,ts,data=sub.get(timeout=.5)
                except direct.queue.Empty:
                    if capture.stop.is_set() or sub.closed.is_set():break
                    kind,ts,data=direct.HEARTBEAT,0,b''
                if sub.closed.is_set():break
                self.wfile.write(direct.pack(kind,ts,data))
                if kind==direct.ERROR:break
        except (BrokenPipeError,ConnectionResetError,ssl.SSLEOFError,ssl.SSLZeroReturnError,TimeoutError):pass
        finally:self.hub.leave_direct(viewer_id);capture.unsubscribe(sub)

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
