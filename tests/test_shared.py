"""Shared packet fan-out and HTTP authorization with a synthetic scrcpy producer."""
import hashlib
import http.client
import json
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import accounts
import app
import direct
import multi


def wait_for(predicate,timeout=5):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if predicate(): return True
        time.sleep(.025)
    return bool(predicate())


class Fanout(unittest.TestCase):
    def setUp(self):
        self.capture=direct.SharedCapture(Mock(),app.PROFILES['1080-60'],'aac')

    def test_late_join_and_audio_filter(self):
        a=self.capture.subscribe(True)
        self.capture.put(direct.SIZE,0,b'size')
        self.capture.put(direct.VIDEO_CONFIG,0,b'sps')
        self.capture.put(direct.AUDIO_CONFIG,0,b'asc')
        self.capture.put(direct.VIDEO_KEY,1,b'idr')
        self.capture.put(direct.VIDEO_DELTA,2,b'old')
        b=self.capture.subscribe(False)
        self.assertEqual([b.get(0)[0] for _ in range(3)],[direct.SIZE,direct.VIDEO_CONFIG,direct.VIDEO_KEY])
        self.capture.put(direct.VIDEO_DELTA,3,b'missed reference')
        self.capture.put(direct.AUDIO_DATA,3,b'secret audio')
        with self.assertRaises(direct.queue.Empty):b.get(0)
        self.capture.put(direct.VIDEO_KEY,4,b'fresh')
        self.capture.put(direct.VIDEO_DELTA,5,b'valid')
        self.assertEqual(b.get(0),(direct.VIDEO_KEY,4,b'fresh'))
        self.assertEqual(b.get(0),(direct.VIDEO_DELTA,5,b'valid'))
        self.assertIn(direct.AUDIO_DATA,[a.get(0)[0] for _ in range(9)])

    def test_slow_client_and_last_viewer(self):
        slow=self.capture.subscribe(True)
        fast=self.capture.subscribe(True)
        self.capture.put(direct.VIDEO_CONFIG,0,b'sps')
        fast.get(0)
        for i in range(direct.SUBSCRIBER_PACKETS+2):
            self.capture.put(direct.VIDEO_KEY,i,b'x')
            self.assertEqual(fast.get(0)[1],i)
        self.assertTrue(slow.closed.is_set())
        self.assertFalse(fast.closed.is_set())
        self.assertEqual(self.capture.count(),1)
        self.capture.unsubscribe(slow)
        self.assertFalse(self.capture.stop.is_set())
        self.capture.unsubscribe(fast)
        self.assertTrue(self.capture.stop.is_set())
        self.assertIsNone(self.capture.subscribe(True))

    def test_byte_and_viewer_limits(self):
        for _ in range(direct.MAX_VIEWERS):
            self.assertIsNotNone(self.capture.subscribe(True))
        self.assertIsNone(self.capture.subscribe(True))
        packet=b'x'*direct.MAX_PACKET
        for i in range(3):self.capture.put(direct.VIDEO_KEY,i,packet)
        self.assertTrue(self.capture.stop.is_set())
        self.assertEqual(self.capture.count(),0)


class SharedHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=accounts.Store(Path(self.tmp.name)/'state')
        self.store.bootstrap('shield','owner-password-long')
        self.owner=self.store.login('shield','owner-password-long')
        self.family_id=self.store.create_user(self.owner,'family','family-password-long','guest',['view','audio'])
        self.silent_id=self.store.create_user(self.owner,'silent','silent-password-long','guest',['view'])
        self.family=self.store.login('family','family-password-long')
        self.silent=self.store.login('silent','silent-password-long')
        self.hub=multi.MultiHub('192.168.1.100:5555','https://shield.example.invalid',self.store)
        self.server=app.ThreadingHTTPServer(('127.0.0.1',0),multi.MultiHandler)
        self.server.hub=self.hub
        self.thread=threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.connections=[]
        self.media=Path(self.tmp.name)/'live'
        self.media.mkdir()
        self.root_patch=patch.object(app,'ROOT',self.media)
        self.root_patch.start()

    def tearDown(self):
        self.hub.stop.set()
        for conn,res in self.connections:
            res.close()
            conn.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        wait_for(lambda:self.hub.shared is None)
        self.root_patch.stop()
        self.tmp.cleanup()

    def open(self,method,path,token,body=None):
        headers={'Origin':self.hub.origin,'X-Shield-Control':'1','Content-Type':'application/json','Cookie':multi.COOKIE+'='+token}
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=4)
        c.request(method,path,json.dumps(body) if body is not None else None,headers)
        r=c.getresponse()
        return c,r

    def request(self,method,path,token,body=None):
        c,r=self.open(method,path,token,body)
        try:return r.status,r.read()
        finally:r.close();c.close()

    def lease(self,token,client,profile=None,audio=None,start=True):
        body={'client':client,'start':start}
        if profile:body['profile']=profile
        if audio:body.update(audio=audio,web_confirmed=audio in ('auto','aac'))
        return self.request('POST','/api/lease',token,body)

    def media_url(self,token,client,gen='a'*16):
        viewer=hashlib.sha256((accounts.token_hash(token).hex()+client).encode()).hexdigest()
        return '/media/'+gen+'/'+viewer+'/seg000000001.ts'

    def fake_generation(self,mode,gen='a'*16):
        folder=self.media/gen
        folder.mkdir(exist_ok=True)
        (folder/'live.m3u8').write_text('#EXTM3U')
        (folder/'seg000000001.ts').write_bytes(b'synthetic media')
        self.hub.generation=gen
        self.hub.generation_config=(self.hub.profile,mode)
        return gen

    def test_audio_probe_permissions_and_consent(self):
        path='/api/audio/capabilities'
        with patch.object(self.hub,'connect',return_value=True) as connect, patch.object(self.hub,'adb',return_value=Mock(returncode=0,stdout=b'30\n')):
            self.assertEqual(self.request('POST',path,'',{})[0],401)
            self.assertEqual(self.request('POST',path,self.silent,{})[0],403)
            connect.assert_not_called()
            for sdk in (None,30):
                if sdk:
                    status,body=self.request('POST',path,self.family,{})
                    self.assertEqual(status,200)
                    self.assertEqual(json.loads(body),{'sdk':30,'duplicate':False})
                for endpoint in ('/api/direct','/api/lease'):
                    data={'profile':'1080-60','client':'f'*32,'start':True}
                    for mode,consent in [('dup',True),('auto',False),('aac',1),('auto','true')]:
                        body=dict(data,audio=mode,web_confirmed=consent)
                        self.assertEqual(self.request('POST',endpoint,self.owner,body)[0],409)
                    self.assertEqual(self.request('POST',endpoint,self.silent,dict(data,audio='auto',web_confirmed=True))[0],403)
            self.assertIsNone(self.hub.capture_status())

    def test_hls_audio_default_duplication_and_last_viewer(self):
        a,b='a'*32,'b'*32
        self.assertEqual(self.lease(self.owner,a)[0],200)
        self.assertEqual(self.hub.audio_mode,'off')
        self.assertEqual(self.lease(self.family,b,audio='auto')[0],409)
        self.assertEqual(self.hub.audio_mode,'off')
        self.request('POST','/api/stop',self.owner,{'client':a})
        with patch.object(self.hub,'connect',return_value=True), patch.object(self.hub,'adb',return_value=Mock(returncode=0,stdout=b'33\n')):
            self.assertTrue(json.loads(self.request('POST','/api/audio/capabilities',self.owner,{})[1])['duplicate'])
        self.assertEqual(self.lease(self.owner,a,audio='dup')[0],200)
        self.assertEqual(self.lease(self.owner,a,start=False)[0],200)
        self.assertEqual(self.lease(self.family,b,audio='auto')[0],409)
        self.assertEqual(self.lease(self.family,b,audio='dup')[0],200)
        self.assertEqual(self.hub.audio_mode,'dup')
        self.request('POST','/api/stop',self.owner,{'client':a})
        self.request('POST','/api/stop',self.family,{'client':b})
        self.assertEqual(self.lease(self.family,b)[0],200)
        self.assertEqual(self.hub.audio_mode,'off')

    def test_audit_http_scopes_and_hls_lifecycle(self):
        def read(token,query=''):
            status,body=self.request('GET','/api/audit'+query,token)
            self.assertEqual(status,200)
            return json.loads(body)
        self.assertEqual(self.request('GET','/api/audit','invalid')[0],401)
        self.assertEqual(self.request('GET','/api/audit?event=unknown',self.owner)[0],400)
        self.assertEqual(self.request('GET','/api/audit?before=9223372036854775808',self.owner)[0],400)
        self.assertEqual(self.request('GET','/api/audit?event=login&event=logout',self.owner)[0],400)
        a='a'*32
        self.assertEqual(self.lease(self.family,a,'1080-60','off')[0],200)
        for _ in range(3):self.assertEqual(self.lease(self.family,a,start=False)[0],200)
        self.assertEqual(len(read(self.family,'?event=hls_start')['events']),1)
        self.assertEqual(self.request('POST','/api/stop',self.family,{'client':a})[0],200)
        self.assertEqual(self.request('POST','/api/stop',self.family,{'client':a})[0],200)
        self.assertEqual(len(read(self.family,'?event=hls_stop')['events']),1)
        self.assertEqual(read(self.family)['scope'],'own')
        self.assertTrue(all(r['actor_name']=='family' for r in read(self.family)['events']))
        self.assertEqual(read(self.owner)['scope'],'all')
        self.assertTrue(any(r['actor_name']=='shield' for r in read(self.owner)['events']))
        self.assertEqual(self.lease(self.family,a,'1080-60','off')[0],200)
        for key in self.hub.leases:self.hub.leases[key]-=26
        self.assertFalse(self.hub.active())
        self.assertEqual(len(read(self.family,'?event=hls_stop')['events']),2)
        self.assertEqual(len(self.hub.viewer_actors),0)

    def test_hls_shared_authorization(self):
        a='a'*32;b='b'*32
        self.assertEqual(self.lease(self.owner,a,'720','aac')[0],200)
        gen=self.fake_generation('aac')
        media=self.media_url(self.owner,a,gen)
        self.assertEqual(self.request('GET',media,self.family)[0],403)
        self.assertEqual(self.request('POST','/api/direct',self.owner,{'profile':'720','audio':'aac'})[0],409)
        self.assertEqual(self.lease(self.silent,b,'1080-60','off')[0],403)
        status,body=self.lease(self.family,b,'1080-60','auto')
        self.assertEqual(status,200)
        s=json.loads(body)
        self.assertEqual((s['profile'],s['audio_mode'],s['viewers']),('720','aac',2))
        self.assertEqual(self.request('GET',media,self.owner)[0],200)
        self.assertEqual(self.request('GET',media,self.family)[0],403)
        family_media=self.media_url(self.family,b,gen)
        self.assertEqual(self.request('GET',family_media,self.family)[0],200)
        self.assertEqual(self.lease(self.owner,a,'480','aac')[0],409)
        # Another session cannot stop the owner's lease using the same client ID.
        self.assertEqual(self.request('POST','/api/stop',self.family,{'client':a})[0],200)
        self.assertEqual(len(self.hub.leases),2)
        self.store.revoke_user(self.owner,self.family_id)
        self.assertEqual(self.request('GET',family_media,self.family)[0],401)
        self.assertEqual(self.request('GET',media,self.owner)[0],200)
        self.assertEqual(len(self.hub.leases),1)
        self.assertEqual(self.request('POST','/api/stop',self.owner,{'client':a})[0],200)
        self.assertFalse(self.hub.active())

    def test_silent_hls_generation_and_expiry(self):
        a='a'*32;b='b'*32
        self.assertEqual(self.lease(self.owner,a,'1080-60','aac')[0],200)
        gen=self.fake_generation('aac')
        media=self.media_url(self.owner,a,gen)
        self.assertEqual(self.lease(self.owner,a,'1080-60','off')[0],200)
        self.assertEqual(self.lease(self.silent,b,'1080-60','off')[0],200)
        # Old audio-containing TS must never be readable by the silent user.
        silent_media=self.media_url(self.silent,b,gen)
        self.assertEqual(self.request('GET',silent_media,self.silent)[0],404)
        self.fake_generation('off')
        self.assertEqual(self.request('GET',silent_media,self.silent)[0],200)
        self.assertEqual(self.lease(self.owner,a,'1080-60','aac')[0],409)
        for key in self.hub.leases:self.hub.leases[key]-=26
        self.assertFalse(self.hub.active())
        self.assertEqual(self.request('GET',silent_media,self.silent)[0],403)

    def test_direct_shared_capture_revocation_and_cleanup(self):
        started=[]
        def fake_start(capture):
            capture.proc=Mock()
            capture.proc.poll.return_value=None
            started.append(capture)
        def fake_close(capture):capture.stop.set()
        def open_view(token,profile,audio):
            c,r=self.open('POST','/api/direct',token,{'profile':profile,'audio':audio,'web_confirmed':True})
            self.connections.append((c,r))
            self.assertEqual(r.status,200)
            return c,r
        def packet(r):
            head=r.read(13)
            if not head:return None
            self.assertEqual(len(head),13)
            kind,ts,n=struct.unpack('!BQI',head)
            return kind,ts,r.read(n)
        def until(r,kind):
            for _ in range(20):
                p=packet(r)
                if p and p[0]==kind:return p
            self.fail('packet not received')
        with patch.object(direct.SharedCapture,'start',fake_start),patch.object(direct.SharedCapture,'close',fake_close):
            a,ar=open_view(self.owner,'720','aac')
            self.assertTrue(wait_for(lambda:len(started)==1))
            cap=started[0]
            cap.put(direct.VIDEO_CONFIG,0,b'sps')
            self.assertEqual(until(ar,direct.VIDEO_CONFIG)[2],b'sps')
            b,br=open_view(self.silent,'1080-60','off')
            self.assertEqual(br.getheader('X-Shield-Profile'),'720')
            self.assertEqual(br.getheader('X-Shield-Audio'),'off')
            self.assertEqual(len(started),1)
            self.assertEqual(cap.count(),2)
            self.assertEqual(self.lease(self.family,'a'*32,'1080-60','aac')[0],409)
            cap.put(direct.AUDIO_CONFIG,0,b'asc')
            cap.put(direct.AUDIO_DATA,1,b'secret')
            cap.put(direct.VIDEO_KEY,2,b'key')
            self.assertEqual(until(ar,direct.AUDIO_DATA)[2],b'secret')
            while True:
                p=packet(br)
                self.assertIsNotNone(p)
                self.assertNotIn(p[0],(direct.AUDIO_CONFIG,direct.AUDIO_DATA))
                if p[0]==direct.VIDEO_KEY:break
            self.store.revoke_user(self.owner,self.silent_id)
            self.assertTrue(wait_for(lambda:cap.count()==1))
            self.assertFalse(cap.stop.is_set())
            cap.put(direct.VIDEO_KEY,3,b'continues')
            self.assertEqual(until(ar,direct.VIDEO_KEY)[2],b'key')
            self.assertEqual(until(ar,direct.VIDEO_KEY)[2],b'continues')
            self.store.logout(self.owner)
            self.assertTrue(wait_for(lambda:self.hub.shared is None))
            self.assertFalse(self.hub.capture_lock.locked())

    def test_delegation_permissions_expiry_and_reclaim(self):
        target_id=self.store.create_user(self.owner,'pilot','pilot-password-long','advanced',['view','control','wake','power','quality'])
        pilot=self.store.login('pilot','pilot-password-long')
        def post(token,path,body):
            return self.request('POST',path,token,body)[0]
        def me(token):
            return json.loads(self.request('GET','/api/me',token)[1])
        self.assertEqual(post(self.family,'/api/control/delegate',{'id':target_id,'minutes':15}),403)
        self.assertEqual(post(self.owner,'/api/control/delegate',{'id':target_id,'minutes':True}),400)
        self.assertEqual(post(self.owner,'/api/control/delegate',{'id':self.family_id,'minutes':15}),403)
        self.assertEqual(post(self.owner,'/api/control/delegate',{'id':target_id,'minutes':15}),200)
        s=me(pilot)
        self.assertEqual(s['controller']['id'],target_id)
        self.assertEqual(s['controls'],{'control':True,'wake':False,'power':False,'quality':False})
        self.assertFalse(me(self.owner)['controls']['control'])
        self.assertTrue(me(self.owner)['controls']['wake'])
        self.assertEqual(post(self.family,'/api/control/reclaim',{}),403)
        self.assertEqual(post(pilot,'/api/control/delegate',{'id':self.family_id,'minutes':5}),403)
        # Actual server-side ADB dispatch, not just displayed status.
        with patch.object(self.hub,'connect',return_value=True),patch.object(self.hub,'adb',return_value=Mock(returncode=0)) as adb:
            self.assertEqual(post(pilot,'/api/key',{'key':'up'}),200)
            self.assertEqual(post(self.owner,'/api/key',{'key':'up'}),403)
            self.assertEqual(post(pilot,'/api/key',{'key':'power'}),403)
            self.assertEqual(adb.call_count,1)
        # A newly logged-in session of the target does not inherit the grant.
        new_pilot=self.store.login('pilot','pilot-password-long')
        self.assertFalse(me(new_pilot)['controls']['control'])
        self.assertEqual(post(pilot,'/api/control/reclaim',{}),200)
        self.assertTrue(me(self.owner)['controls']['control'])
        self.assertEqual(post(self.owner,'/api/control/delegate',{'id':target_id,'minutes':5}),200)
        self.hub.delegation['until']=time.monotonic()-1
        self.assertIsNone(me(pilot)['delegation'])
        self.assertTrue(me(self.owner)['controls']['control'])
        self.assertEqual(post(self.owner,'/api/control/delegate',{'id':target_id,'minutes':5}),200)
        with self.store.db() as c:c.execute('UPDATE sessions SET seen=0 WHERE user_id=?',(target_id,))
        # Heartbeat cannot resurrect a stale grant.
        self.assertEqual(post(pilot,'/api/presence',{}),200)
        self.assertIsNone(me(pilot)['delegation'])

    def test_higher_priority_and_revocation_cancel_delegation(self):
        admin_id=self.store.create_user(self.owner,'admin','admin-password-long','admin')
        pilot_id=self.store.create_user(self.owner,'pilot','pilot-password-long','user')
        admin=self.store.login('admin','admin-password-long')
        pilot=self.store.login('pilot','pilot-password-long')
        self.store.logout(self.owner)
        self.assertEqual(self.request('POST','/api/control/delegate',admin,{'id':pilot_id,'minutes':30})[0],200)
        owner=self.store.login('shield','owner-password-long')
        status,body=self.request('GET','/api/me',pilot)
        self.assertEqual(status,200)
        self.assertIsNone(json.loads(body)['delegation'])
        self.assertTrue(json.loads(self.request('GET','/api/me',owner)[1])['controls']['control'])
        self.assertEqual(self.request('POST','/api/control/delegate',owner,{'id':pilot_id,'minutes':5})[0],200)
        self.assertEqual(self.request('POST','/api/users/revoke',owner,{'id':pilot_id})[0],200)
        self.assertIsNone(json.loads(self.request('GET','/api/me',owner)[1])['delegation'])
        self.assertEqual(self.request('GET','/api/me',pilot)[0],401)
        self.assertGreater(admin_id,0)

    def test_privacy_persistence_and_hls_generation_isolation(self):
        admin_id=self.store.create_user(self.owner,'admin','admin-password-long','admin')
        admin=self.store.login('admin','admin-password-long')
        a='a'*32;b='b'*32;c='c'*32
        self.assertEqual(self.lease(self.owner,a,'1080-60','off')[0],200)
        self.assertEqual(self.lease(self.family,b,'1080-60','off')[0],200)
        gen=self.fake_generation('off')
        old=self.media_url(self.family,b,gen)
        self.assertEqual(self.request('GET',old,self.family)[0],200)
        self.assertEqual(self.request('POST','/api/privacy',admin,{'enabled':True})[0],403)
        self.assertEqual(self.request('POST','/api/privacy',self.owner,{'enabled':1})[0],400)
        self.assertEqual(self.request('POST','/api/privacy',self.owner,{'enabled':True})[0],200)
        self.assertIsNone(self.hub.generation)
        self.assertFalse(self.hub.active())
        self.assertEqual(self.request('GET',old,self.family)[0],403)
        self.assertEqual(self.lease(self.family,b,'1080-60','off')[0],403)
        self.assertEqual(self.request('POST','/api/direct',admin,{'profile':'1080-60','audio':'off'})[0],403)
        self.assertEqual(self.request('POST','/api/key',admin,{'key':'up'})[0],403)
        s=json.loads(self.request('GET','/api/me',admin)[1])
        self.assertTrue(s['private'])
        self.assertFalse(s['view_allowed'])
        self.assertIsNone(s['capture'])
        self.assertTrue(accounts.Store(self.store.directory).private())
        restarted=multi.MultiHub(self.hub.device,self.hub.origin,accounts.Store(self.store.directory))
        self.assertTrue(restarted.private)
        self.assertEqual(self.lease(self.owner,c,'1080-60','off')[0],200)
        privategen=self.fake_generation('off','b'*16)
        private_media=self.media_url(self.owner,c,privategen)
        self.assertEqual(self.request('GET',private_media,self.owner)[0],200)
        self.assertEqual(self.request('POST','/api/privacy',admin,{'enabled':False})[0],403)
        self.assertEqual(self.request('POST','/api/privacy',self.owner,{'enabled':False})[0],200)
        self.assertFalse(accounts.Store(self.store.directory).private())
        self.assertEqual(self.lease(self.owner,c,start=False)[0],409)
        self.assertEqual(self.request('GET',private_media,self.owner)[0],403)
        self.assertEqual(self.lease(self.family,b,'1080-60','off')[0],200)
        self.fake_generation('off','c'*16)
        self.assertEqual(self.request('GET',self.media_url(self.family,b,privategen),self.family)[0],404)
        self.assertEqual(self.request('GET',self.media_url(self.family,b,'c'*16),self.family)[0],200)
        self.assertGreater(admin_id,0)

    def test_kick_hls_individual_playback_and_no_automatic_rejoin(self):
        a,b,c='a'*32,'b'*32,'c'*32
        self.assertEqual(self.lease(self.owner,a,'1080-60','off')[0],200)
        self.assertEqual(self.lease(self.family,b,'1080-60','off')[0],200)
        self.assertEqual(self.lease(self.family,c,'1080-60','off')[0],200)
        gen=self.fake_generation('off')
        # Playlists have per-playback URLs; relative segment paths inherit them.
        _,body=self.lease(self.family,b,start=False)
        self.assertEqual(json.loads(body)['stream'],self.media_url(self.family,b,gen).replace('seg000000001.ts','live.m3u8'))
        owner_rows=json.loads(self.request('GET','/api/viewers',self.owner)[1])['viewers']
        self.assertEqual(len(owner_rows),3)
        family_rows=json.loads(self.request('GET','/api/viewers',self.family)[1])['viewers']
        self.assertEqual(len(family_rows),2)
        self.assertTrue(all(row['name']=='family' for row in family_rows))
        owner_id=next(row['id'] for row in owner_rows if row['name']=='shield')
        self.assertEqual(self.request('POST','/api/viewers/kick',self.family,{'id':owner_id})[0],403)
        kicked_url=self.media_url(self.family,b,gen)
        kicked_id=kicked_url.split('/')[3]
        self.assertIn(kicked_id,{r['id'] for r in family_rows})
        self.assertEqual(self.request('POST','/api/viewers/kick',self.owner,{'id':kicked_id})[0],200)
        self.assertEqual(self.request('GET',kicked_url,self.family)[0],403)
        self.assertEqual(self.lease(self.family,b,start=False)[0],409)
        self.assertEqual(self.lease(self.family,b,'720','off',start=False)[0],409)
        self.assertEqual(self.request('GET',self.media_url(self.family,c,gen),self.family)[0],200)
        self.assertEqual(self.request('GET',self.media_url(self.owner,a,gen),self.owner)[0],200)
        self.assertEqual(self.request('GET','/api/me',self.family)[0],200)
        self.assertEqual(self.lease(self.family,'d'*32,'1080-60','off')[0],200)

    def test_direct_kick_isolated_and_privacy_closes_all(self):
        started=[]
        def fake_start(capture):
            capture.proc=Mock()
            capture.proc.poll.return_value=None
            started.append(capture)
        def fake_close(capture):capture.stop.set()
        def open_view(token):
            c,r=self.open('POST','/api/direct',token,{'profile':'1080-60','audio':'off'})
            self.connections.append((c,r))
            self.assertEqual(r.status,200)
            return r
        with patch.object(direct.SharedCapture,'start',fake_start),patch.object(direct.SharedCapture,'close',fake_close):
            first=open_view(self.owner)
            second=open_view(self.family)
            self.assertTrue(wait_for(lambda:len(started)==1))
            cap=started[0]
            self.assertEqual(cap.count(),2)
            rows=json.loads(self.request('GET','/api/viewers',self.owner)[1])['viewers']
            viewer=next(row for row in rows if row['name']=='family')
            self.assertEqual(self.request('POST','/api/viewers/kick',self.owner,{'id':viewer['id']})[0],200)
            self.assertEqual(cap.count(),1)
            self.assertFalse(cap.stop.is_set())
            self.assertEqual(len(self.store.audit(self.family,'direct_start')['events']),1)
            self.assertEqual(len(self.store.audit(self.family,'direct_stop')['events']),1)
            self.assertEqual(self.request('GET','/api/me',self.family)[0],200)
            # Other viewer may continue taking packets.
            cap.put(direct.VIDEO_KEY,1,b'continues')
            for _ in range(10):
                data=first.read(13)
                self.assertEqual(len(data),13)
                kind,_,length=struct.unpack('!BQI',data)
                payload=first.read(length)
                if kind==direct.VIDEO_KEY:
                    self.assertEqual(payload,b'continues')
                    break
            else:self.fail('Remaining viewer did not receive data')
            third=open_view(self.family)
            self.assertEqual(cap.count(),2)
            self.assertEqual(self.request('POST','/api/privacy',self.owner,{'enabled':True})[0],200)
            self.assertTrue(cap.stop.is_set())
            self.assertTrue(wait_for(lambda:self.hub.shared is None))
            self.assertEqual(self.request('POST','/api/direct',self.family,{'profile':'1080-60','audio':'off'})[0],403)
            self.assertEqual(self.request('POST','/api/privacy',self.owner,{'enabled':False})[0],200)
            fourth=open_view(self.family)
            self.assertTrue(wait_for(lambda:len(started)==2))
            self.assertIsNot(started[0],started[1])
            self.assertIsNone(started[1].last_key)
