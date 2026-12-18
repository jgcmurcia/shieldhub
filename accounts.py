"""Local multiuser authentication store.

Only the application process should have access to the private state directory.
Raw session tokens and passwords are never persisted.
"""
import base64
import contextlib
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path

ROLES={'owner':100,'admin':80,'advanced':50,'user':20,'guest':0}
PERMISSIONS=frozenset({'view','audio','control','wake','power','quality','manage_users','security'})
DEFAULTS={
    'owner':PERMISSIONS,
    'admin':PERMISSIONS-{'security'},
    'advanced':frozenset({'view','audio','control','wake','quality'}),
    'user':frozenset({'view','audio','control'}),
    'guest':frozenset({'view','audio'}),
}
# Role ceilings prevent a lower role from gaining management/security privileges.
CEILINGS={**DEFAULTS,'advanced':DEFAULTS['advanced']|{'power'},'user':DEFAULTS['user']|{'wake','power','quality'},'guest':DEFAULTS['guest']}
TOKEN_TTL=12*3600
PRESENCE_TTL=30
AUDIT_TTL=30*24*3600
AUDIT_MAX=10000
AUDIT_PAGE=50
AUDIT_EVENTS=frozenset({'bootstrap','login','logout','user_create','user_edit','user_disable',
    'sessions_revoke','password_change','privacy_on','privacy_off','delegate','reclaim',
    'viewer_kick','direct_start','direct_stop','hls_start','hls_stop','remote','wake','power'})
AUDIT_EVENTS=AUDIT_EVENTS | {'totp_enable','totp_disable','recovery_rotate','recovery_use'}
AUDIT_RESULTS=frozenset({'ok','denied','error'})
NAME=re.compile(r'[a-z0-9][a-z0-9_.-]{2,31}\Z',re.ASCII)

def username(value):
    if not isinstance(value,str) or not NAME.fullmatch(value): raise ValueError('Invalid username')
    return value

def password_bytes(value):
    if not isinstance(value,str): raise ValueError('Invalid password')
    b=value.encode('utf-8')
    if not 12<=len(b)<=256: raise ValueError('Password must be 12–256 UTF-8 bytes')
    return b

def password_hash(password,salt=None):
    raw=password_bytes(password)
    salt=secrets.token_bytes(16) if salt is None else salt
    # OWASP alternative scrypt profile N=2^15, r=8, p=3; 32 MiB memory.
    digest=hashlib.scrypt(raw,salt=salt,n=32768,r=8,p=3,dklen=32,maxmem=64*1024*1024)
    return salt+digest

def verify_password(password,stored):
    try:
        if len(stored)!=48: return False
        return hmac.compare_digest(password_hash(password,stored[:16]),stored)
    except (ValueError,TypeError,UnicodeError): return False

def token_hash(token):
    if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token): raise ValueError('Invalid session')
    return hashlib.sha256(token.encode('ascii')).digest()

class FactorRequired(Exception):
    pass

def totp_code(secret,step,digits=6):
    """RFC 4226/6238 HMAC-SHA1 dynamic truncation."""
    digest=hmac.new(secret,step.to_bytes(8,'big'),hashlib.sha1).digest()
    off=digest[-1]&15
    value=int.from_bytes(digest[off:off+4],'big')&0x7fffffff
    return str(value%10**digits).zfill(digits)

def match_totp(secret,code,now,last=-1):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):return None
    step=int(now//30)
    for candidate in (step,step-1,step+1):
        if candidate>=0 and candidate>last and hmac.compare_digest(totp_code(secret,candidate),code):
            return candidate
    return None

def recovery_hash(code):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9a-fA-F]{8}(?:-?[0-9a-fA-F]{8}){3}',code):return None
    return hashlib.sha256(b'ShieldHub recovery v1:'+bytes.fromhex(code.replace('-',''))).digest()

class Store:
    def __init__(self,directory):
        self.directory=Path(directory)
        self.directory.mkdir(mode=0o700,parents=False,exist_ok=True)
        if self.directory.is_symlink() or self.directory.stat().st_uid!=os.getuid() or self.directory.stat().st_mode&0o077:
            raise PermissionError('State directory must be private and owned by the process')
        self.path=self.directory/'accounts.sqlite3'
        fd=os.open(self.path,os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR,0o600)
        os.close(fd)
        if self.path.stat().st_uid!=os.getuid() or self.path.stat().st_mode&0o077:
            raise PermissionError('Database must be private and owned by the process')
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                password BLOB NOT NULL,
                role TEXT NOT NULL,
                permissions TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token BLOB PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created REAL NOT NULL,
                expires REAL NOT NULL,
                seen REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
            CREATE TABLE IF NOT EXISTS privacy (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
            );
            INSERT OR IGNORE INTO privacy VALUES(1,0);
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created REAL NOT NULL,
                actor_id INTEGER,
                actor_name TEXT,
                event TEXT NOT NULL,
                outcome TEXT NOT NULL,
                target TEXT
            );
            CREATE INDEX IF NOT EXISTS audit_actor ON audit(actor_id,id);
            CREATE INDEX IF NOT EXISTS audit_created ON audit(created);
            CREATE TABLE IF NOT EXISTS totp (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                secret BLOB NOT NULL,
                last_step INTEGER NOT NULL,
                failures INTEGER NOT NULL DEFAULT 0,
                blocked_until REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS totp_pending (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                session BLOB NOT NULL,
                secret BLOB NOT NULL,
                expires REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS recovery_codes (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                digest BLOB NOT NULL,
                PRIMARY KEY(user_id,digest)
            );
            """)
            self._prune_audit(c,time.time())
            c.execute("DELETE FROM totp_pending WHERE expires<=?",(time.time(),))
    @staticmethod
    def _prune_audit(c,now):
        c.execute('DELETE FROM audit WHERE created<?',(now-AUDIT_TTL,))
        c.execute('DELETE FROM audit WHERE id <= COALESCE((SELECT id FROM audit ORDER BY id DESC LIMIT 1 OFFSET ?),0)',(AUDIT_MAX,))
    @staticmethod
    def _audit(c,event,actor=None,target=None,outcome='ok',now=None,interval=0):
        """Only fixed event codes and validated account names, never request bodies."""
        if event not in AUDIT_EVENTS or outcome not in AUDIT_RESULTS: raise ValueError('Invalid audit event')
        now=time.time() if now is None else now
        actor_id=actor['id'] if actor else None
        name=username(actor['name']) if actor else None
        if target is not None: target=username(target)
        if interval and c.execute('SELECT 1 FROM audit WHERE actor_id IS ? AND event=? AND outcome=? AND created>? LIMIT 1',
                                  (actor_id,event,outcome,now-interval)).fetchone(): return
        c.execute('INSERT INTO audit(created,actor_id,actor_name,event,outcome,target) VALUES(?,?,?,?,?,?)',
                  (now,actor_id,name,event,outcome,target))
        Store._prune_audit(c,now)
    def audit_event(self,event,actor=None,target=None,outcome='ok',interval=0,now=None):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._audit(c,event,actor,target,outcome,now,interval)
            c.commit()
    def audit(self,token,event=None,outcome=None,before=None,now=None):
        now=time.time() if now is None else now
        if event is not None and event not in AUDIT_EVENTS: raise ValueError('Invalid event')
        if outcome is not None and outcome not in AUDIT_RESULTS: raise ValueError('Invalid outcome')
        if before is not None and (type(before) is not int or not 1<=before<=9223372036854775807): raise ValueError('Invalid cursor')
        with self.db() as c:
            c.execute('BEGIN')
            actor=self._session(c,token,now)
            if not actor: raise PermissionError('Not authorized')
            owner=actor['role']=='owner' and 'security' in self.perms(actor)
            where=['created>=?']; params=[now-AUDIT_TTL]
            if not owner: where.append('actor_id=?'); params.append(actor['id'])
            for col,value in (('event',event),('outcome',outcome)):
                if value is not None: where.append(col+'=?'); params.append(value)
            if before is not None: where.append('id<?'); params.append(before)
            rows=c.execute('SELECT id,created,actor_name,event,outcome,target FROM audit WHERE '+' AND '.join(where)+' ORDER BY id DESC LIMIT ?',(*params,AUDIT_PAGE+1)).fetchall()
            return {'scope':'all' if owner else 'own','events':[dict(r) for r in rows[:AUDIT_PAGE]],
                    'next':rows[AUDIT_PAGE-1]['id'] if len(rows)>AUDIT_PAGE else None,
                    'days':AUDIT_TTL//86400,'max_events':AUDIT_MAX}
    @contextlib.contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        try: yield c
        finally: c.close()
    @staticmethod
    def perms(row):
        return frozenset(row['permissions'].split(','))-{''}
    @staticmethod
    def info(row):
        return {'id':row['id'],'name':row['name'],'role':row['role'],'priority':ROLES[row['role']],'permissions':sorted(Store.perms(row))}
    def bootstrap(self,name,password):
        name=username(name); hashed=password_hash(password)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): raise PermissionError('Already initialized')
            cur=c.execute('INSERT INTO users(name,password,role,permissions) VALUES(?,?,?,?)',(name,hashed,'owner',','.join(sorted(PERMISSIONS))))
            self._audit(c,'bootstrap',{'id':cur.lastrowid,'name':name})
            c.commit()
    def login(self,name,password,now=None,code=None):
        now=time.time() if now is None else now
        try: name=username(name); password_bytes(password)
        except (ValueError,UnicodeError):
            self.audit_event('login',outcome='denied',now=now,interval=5)
            return None
        with self.db() as c:
            row=c.execute('SELECT * FROM users WHERE name=?',(name,)).fetchone()
        # Perform the same KDF for missing/disabled accounts. HTTP layer must add rate limiting.
        stored=row['password'] if row else bytes(48)
        valid=verify_password(password,stored)
        if not row or not valid or not row['enabled']:
            self.audit_event('login',outcome='denied',now=now,interval=5)
            return None
        token=secrets.token_urlsafe(32)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT * FROM users WHERE id=?',(row['id'],)).fetchone()
            if not current or not current['enabled'] or current['password']!=stored: return None
            if c.execute('SELECT 1 FROM totp WHERE user_id=?',(current['id'],)).fetchone():
                if code is None or code=='': raise FactorRequired()
                if not self._consume_factor(c,current,code,now):
                    self._audit(c,'login',outcome='denied',now=now,interval=5)
                    c.commit()
                    return None
            c.execute('DELETE FROM sessions WHERE expires<=?',(now,))
            # Bound persistent sessions per account.
            c.execute('DELETE FROM sessions WHERE user_id=? AND token NOT IN (SELECT token FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT 7)',(row['id'],row['id']))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?,?)',(token_hash(token),row['id'],now,now+TOKEN_TTL,now))
            self._audit(c,'login',current,now=now)
            c.commit()
        return token
    @staticmethod
    def _session(c,token,now):
        try: digest=token_hash(token)
        except ValueError: return None
        return c.execute('SELECT u.*,s.created,s.seen,s.expires FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.enabled=1',(digest,now)).fetchone()
    def session(self,token,now=None,touch=False):
        now=time.time() if now is None else now
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=self._session(c,token,now)
            if row and touch: c.execute('UPDATE sessions SET seen=? WHERE token=?',(now,token_hash(token)))
            c.commit()
        return self.info(row) if row else None
    def logout(self,token):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._session(c,token,time.time())
            try: c.execute('DELETE FROM sessions WHERE token=?',(token_hash(token),))
            except ValueError: pass
            if actor: self._audit(c,'logout',actor)
            c.commit()
    @staticmethod
    def _manager(c,token,now):
        actor=Store._session(c,token,now)
        if not actor or 'manage_users' not in Store.perms(actor): raise PermissionError('Not authorized')
        return actor
    @staticmethod
    def _can_manage(actor,role,perms):
        if role not in ROLES or ROLES[actor['role']]<=ROLES[role]:
            raise PermissionError('Cannot manage same/higher role')
        if not perms<=CEILINGS[role] or not perms<=Store.perms(actor):
            raise PermissionError('Cannot grant these permissions')
    def create_user(self,actor_token,name,password,role,permissions=None,now=None):
        now=time.time() if now is None else now
        name=username(name)
        if role not in ROLES: raise ValueError('Invalid role')
        perms=DEFAULTS[role] if permissions is None else frozenset(permissions)
        # Authorize before doing expensive work, and recheck in the write transaction.
        with self.db() as c: self._can_manage(self._manager(c,actor_token,now),role,perms)
        hashed=password_hash(password)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._manager(c,actor_token,now)
            self._can_manage(actor,role,perms)
            cur=c.execute('INSERT INTO users(name,password,role,permissions) VALUES(?,?,?,?)',(name,hashed,role,','.join(sorted(perms))))
            self._audit(c,'user_create',actor,name,now=now)
            c.commit()
            return cur.lastrowid
    def disable_user(self,actor_token,user_id,now=None):
        now=time.time() if now is None else now
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._manager(c,actor_token,now)
            target=c.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
            if not target or ROLES[actor['role']]<=ROLES[target['role']]: raise PermissionError('Cannot disable this user')
            c.execute('UPDATE users SET enabled=0 WHERE id=?',(user_id,))
            c.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
            self._audit(c,'user_disable',actor,target['name'],now=now)
            c.commit()
    @staticmethod
    def _controller(c,now):
        # Presence means a fresh authenticated heartbeat, not just an old cookie.
        rows=c.execute('SELECT u.*, MIN(s.created) AS first_session FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.expires>? AND s.seen>? AND u.enabled=1 GROUP BY u.id',(now,now-PRESENCE_TTL)).fetchall()
        eligible=[r for r in rows if 'control' in Store.perms(r)]
        return min(eligible,key=lambda r:(-ROLES[r['role']],r['first_session'],r['id'])) if eligible else None
    def controller(self,now=None):
        now=time.time() if now is None else now
        with self.db() as c: row=self._controller(c,now)
        return self.info(row) if row else None
    def can_control(self,token,permission='control',now=None):
        now=time.time() if now is None else now
        if permission not in {'control','wake','power','quality'}: return False
        with self.db() as c:
            c.execute('BEGIN')
            user=self._session(c,token,now)
            controller=self._controller(c,now)
            return bool(user and controller and user['id']==controller['id'] and permission in self.perms(user))

    def private(self):
        with self.db() as c:
            return bool(c.execute('SELECT enabled FROM privacy WHERE singleton=1').fetchone()[0])

    def set_private(self,token,enabled):
        if type(enabled) is not bool: raise ValueError('Invalid privacy mode')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._session(c,token,time.time())
            if not actor or actor['role']!='owner' or 'security' not in self.perms(actor):
                raise PermissionError('Owner only')
            if bool(c.execute('SELECT enabled FROM privacy WHERE singleton=1').fetchone()[0])!=enabled:
                c.execute('UPDATE privacy SET enabled=? WHERE singleton=1',(int(enabled),))
                self._audit(c,'privacy_on' if enabled else 'privacy_off',actor)
            c.commit()

    def control_snapshot(self,token,now=None):
        """One DB snapshot for presence, controller and session-bound delegation.
        Digests are process-internal only; never serialize them to the browser.
        """
        now=time.time() if now is None else now
        with self.db() as c:
            c.execute('BEGIN')
            actor=self._session(c,token,now)
            rows=c.execute("""SELECT u.*,s.token AS digest,s.created AS first_session
                FROM sessions s JOIN users u ON u.id=s.user_id
                WHERE s.expires>? AND s.seen>? AND u.enabled=1""",(now,now-PRESENCE_TTL)).fetchall()
            c.commit()
        ordered=sorted((r for r in rows if 'control' in self.perms(r)),
                       key=lambda r:(-ROLES[r['role']],r['first_session'],r['id']))
        present={}; digests={}
        for row in ordered:
            present.setdefault(row['id'],self.info(row))
            digests.setdefault(row['id'],set()).add(row['digest'])
        return (self.info(actor) if actor else None,list(present.values()),digests)

    def initialized(self):
        with self.db() as c:
            return bool(c.execute('SELECT 1 FROM users LIMIT 1').fetchone())

    def list_users(self,token):
        now=time.time()
        with self.db() as c:
            actor=self._manager(c,token,now)
            rows=c.execute('SELECT * FROM users ORDER BY id').fetchall()
            return [{**self.info(r),'enabled':bool(r['enabled']),
                     'editable':ROLES[actor['role']]>ROLES[r['role']],
                     'sessions':c.execute('SELECT COUNT(*) FROM sessions WHERE user_id=? AND expires>?',(r['id'],now)).fetchone()[0]}
                    for r in rows if r['id']==actor['id'] or ROLES[actor['role']]>ROLES[r['role']]]

    def edit_user(self,token,user_id,role,permissions,enabled):
        if type(user_id) is not int or role not in ROLES or type(enabled) is not bool:
            raise ValueError('Invalid account')
        perms=frozenset(permissions)
        now=time.time()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._manager(c,token,now)
            target=c.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
            if not target or ROLES[actor['role']]<=ROLES[target['role']]:
                raise PermissionError('Cannot manage this user')
            self._can_manage(actor,role,perms)
            c.execute('UPDATE users SET role=?,permissions=?,enabled=? WHERE id=?',
                      (role,','.join(sorted(perms)),int(enabled),user_id))
            c.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
            self._audit(c,'user_edit',actor,target['name'],now=now)
            c.commit()

    def revoke_user(self,token,user_id):
        if type(user_id) is not int: raise ValueError('Invalid account')
        now=time.time()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._session(c,token,now)
            target=c.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
            if not actor or not target or (actor['id']!=user_id and
                ('manage_users' not in self.perms(actor) or ROLES[actor['role']]<=ROLES[target['role']])):
                raise PermissionError('Cannot revoke this user')
            c.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
            self._audit(c,'sessions_revoke',actor,target['name'],now=now)
            c.commit()

    def sessions(self,token):
        now=time.time()
        with self.db() as c:
            actor=self._session(c,token,now)
            if not actor: raise PermissionError('Not authorized')
            rows=c.execute('SELECT token,created,seen,expires FROM sessions WHERE user_id=? AND expires>? ORDER BY created DESC',(actor['id'],now)).fetchall()
            return [{'current':hmac.compare_digest(r['token'],token_hash(token)),
                     'created':r['created'],'seen':r['seen'],'expires':r['expires']} for r in rows]

    def change_password(self,token,old,new,code=None):
        now=time.time()
        with self.db() as c:
            actor=self._session(c,token,now)
            if not actor: raise PermissionError('Not authorized')
        if not verify_password(old,actor['password']): raise PermissionError('Wrong password')
        hashed=password_hash(new)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            current=self._session(c,token,time.time())
            if not current or current['password']!=actor['password']: raise PermissionError('Not authorized')
            if not self._consume_factor(c,current,code,time.time()):
                c.commit()
                raise PermissionError('Invalid second factor')
            c.execute('DELETE FROM totp_pending WHERE user_id=?',(current['id'],))
            c.execute('UPDATE users SET password=? WHERE id=?',(hashed,current['id']))
            c.execute('DELETE FROM sessions WHERE user_id=?',(current['id'],))
            self._audit(c,'password_change',current)
            c.commit()

    @staticmethod
    def _consume_factor(c,actor,code,now):
        uid=actor['id']
        factor=c.execute('SELECT * FROM totp WHERE user_id=?',(uid,)).fetchone()
        if not factor:return True
        if factor['blocked_until']>now:return False
        step=match_totp(factor['secret'],code,now,factor['last_step'])
        if step is not None:
            c.execute('UPDATE totp SET last_step=?,failures=0,blocked_until=0 WHERE user_id=?',(step,uid))
            return True
        digest=recovery_hash(code)
        if digest is not None and c.execute('DELETE FROM recovery_codes WHERE user_id=? AND digest=?',(uid,digest)).rowcount==1:
            c.execute('UPDATE totp SET failures=0,blocked_until=0 WHERE user_id=?',(uid,))
            Store._audit(c,'recovery_use',actor,now=now)
            return True
        failures=(0 if factor['blocked_until'] else factor['failures'])+1
        c.execute('UPDATE totp SET failures=?,blocked_until=? WHERE user_id=?',
                  (failures,now+300 if failures>=5 else 0,uid))
        return False

    def factor_status(self,token,now=None):
        now=time.time() if now is None else now
        with self.db() as c:
            c.execute('BEGIN')
            actor=self._session(c,token,now)
            if not actor:raise PermissionError()
            uid=actor['id']
            return {'enabled':bool(c.execute('SELECT 1 FROM totp WHERE user_id=?',(uid,)).fetchone()),
                    'recovery_remaining':c.execute('SELECT COUNT(*) FROM recovery_codes WHERE user_id=?',(uid,)).fetchone()[0]}

    def _reauth(self,token,password,now):
        with self.db() as c:actor=self._session(c,token,now)
        if not actor or not verify_password(password,actor['password']):raise PermissionError()
        return actor

    @staticmethod
    def _recheck(c,token,actor,now):
        current=Store._session(c,token,now)
        if not current or current['id']!=actor['id'] or current['password']!=actor['password']:raise PermissionError()
        return current

    def factor_begin(self,token,password,now=None):
        now=time.time() if now is None else now
        actor=self._reauth(token,password,now)
        secret=secrets.token_bytes(20)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._recheck(c,token,actor,now)
            if c.execute('SELECT 1 FROM totp WHERE user_id=?',(actor['id'],)).fetchone():raise PermissionError()
            c.execute('DELETE FROM totp_pending WHERE expires<=?',(now,))
            c.execute('INSERT OR REPLACE INTO totp_pending VALUES(?,?,?,?)',(actor['id'],token_hash(token),secret,now+300))
            c.commit()
        return {'secret':base64.b32encode(secret).decode('ascii'),'expires_in':300}

    @staticmethod
    def _new_recovery(c,uid):
        c.execute('DELETE FROM recovery_codes WHERE user_id=?',(uid,))
        codes=[]
        for _ in range(10):
            raw=secrets.token_hex(16)
            code='-'.join(raw[i:i+8] for i in range(0,32,8))
            c.execute('INSERT INTO recovery_codes VALUES(?,?)',(uid,recovery_hash(code)))
            codes.append(code)
        return codes

    @staticmethod
    def _revoke_other_sessions(c,uid,token):
        c.execute('DELETE FROM sessions WHERE user_id=? AND token!=?',(uid,token_hash(token)))

    def factor_confirm(self,token,code,now=None):
        now=time.time() if now is None else now
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._session(c,token,now)
            if not actor:raise PermissionError()
            uid=actor['id']
            pending=c.execute('SELECT * FROM totp_pending WHERE user_id=? AND session=? AND expires>?',(uid,token_hash(token),now)).fetchone()
            if not pending or c.execute('SELECT 1 FROM totp WHERE user_id=?',(uid,)).fetchone():raise PermissionError()
            step=match_totp(pending['secret'],code,now)
            if step is None:raise PermissionError()
            c.execute('INSERT INTO totp(user_id,secret,last_step) VALUES(?,?,?)',(uid,pending['secret'],step))
            c.execute('DELETE FROM totp_pending WHERE user_id=?',(uid,))
            codes=self._new_recovery(c,uid)
            self._revoke_other_sessions(c,uid,token)
            self._audit(c,'totp_enable',actor,now=now)
            c.commit()
            return {'recovery_codes':codes}

    def factor_manage(self,token,password,code,disable=False,now=None):
        now=time.time() if now is None else now
        actor=self._reauth(token,password,now)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            actor=self._recheck(c,token,actor,now)
            uid=actor['id']
            if not c.execute('SELECT 1 FROM totp WHERE user_id=?',(uid,)).fetchone():raise PermissionError()
            if not self._consume_factor(c,actor,code,now):
                c.commit()
                raise PermissionError()
            if disable:
                c.execute('DELETE FROM totp WHERE user_id=?',(uid,))
                c.execute('DELETE FROM recovery_codes WHERE user_id=?',(uid,))
                c.execute('DELETE FROM totp_pending WHERE user_id=?',(uid,))
                result={'enabled':False}
            else:result={'recovery_codes':self._new_recovery(c,uid)}
            self._revoke_other_sessions(c,uid,token)
            self._audit(c,'totp_disable' if disable else 'recovery_rotate',actor,now=now)
            c.commit()
            return result
