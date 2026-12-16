"""Shared packet fan-out and HTTP authorization with a synthetic scrcpy producer."""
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

    def lease(self,token,client,profile=None,audio=None):
        body={'client':client}
        if profile:body['profile']=profile
        if audio:body['audio']=audio
        return self.request('POST','/api/lease',token,body)

    def fake_generation(self,mode):
        gen='a'*16
        folder=self.media/gen
        folder.mkdir(exist_ok=True)
        (folder/'live.m3u8').write_text('#EXTM3U')
        (folder/'seg000000001.ts').write_bytes(b'synthetic media')
        self.hub.generation=gen
        self.hub.generation_config=(self.hub.profile,mode)
        return '/media/'+gen+'/seg000000001.ts'

    def test_hls_shared_authorization(self):
        a='a'*32;b='b'*32
        self.assertEqual(self.lease(self.owner,a,'720','aac')[0],200)
        media=self.fake_generation('aac')
        self.assertEqual(self.request('GET',media,self.family)[0],403)
        self.assertEqual(self.request('POST','/api/direct',self.owner,{'profile':'720','audio':'aac'})[0],409)
        self.assertEqual(self.lease(self.silent,b,'1080-60','off')[0],403)
        status,body=self.lease(self.family,b,'1080-60','auto')
        self.assertEqual(status,200)
        s=json.loads(body)
        self.assertEqual((s['profile'],s['audio_mode'],s['viewers']),('720','aac',2))
        self.assertEqual(self.request('GET',media,self.owner)[0],200)
        self.assertEqual(self.request('GET',media,self.family)[0],200)
        self.assertEqual(self.lease(self.owner,a,'480','aac')[0],409)
        # Another session cannot stop the owner's lease using the same client ID.
        self.assertEqual(self.request('POST','/api/stop',self.family,{'client':a})[0],200)
        self.assertEqual(len(self.hub.leases),2)
        self.store.revoke_user(self.owner,self.family_id)
        self.assertEqual(self.request('GET',media,self.family)[0],401)
        self.assertEqual(self.request('GET',media,self.owner)[0],200)
        self.assertEqual(len(self.hub.leases),1)
        self.assertEqual(self.request('POST','/api/stop',self.owner,{'client':a})[0],200)
        self.assertFalse(self.hub.active())

    def test_silent_hls_generation_and_expiry(self):
        a='a'*32;b='b'*32
        self.assertEqual(self.lease(self.owner,a,'1080-60','aac')[0],200)
        media=self.fake_generation('aac')
        self.assertEqual(self.lease(self.owner,a,'1080-60','off')[0],200)
        self.assertEqual(self.lease(self.silent,b,'1080-60','off')[0],200)
        # Old audio-containing TS must never be readable by the silent user.
        self.assertEqual(self.request('GET',media,self.silent)[0],404)
        self.fake_generation('off')
        self.assertEqual(self.request('GET',media,self.silent)[0],200)
        self.assertEqual(self.lease(self.owner,a,'1080-60','aac')[0],409)
        for key in self.hub.leases:self.hub.leases[key]-=26
        self.assertFalse(self.hub.active())
        self.assertEqual(self.request('GET',media,self.silent)[0],403)

    def test_direct_shared_capture_revocation_and_cleanup(self):
        started=[]
        def fake_start(capture):
            capture.proc=Mock()
            capture.proc.poll.return_value=None
            started.append(capture)
        def fake_close(capture):capture.stop.set()
        def open_view(token,profile,audio):
            c,r=self.open('POST','/api/direct',token,{'profile':profile,'audio':audio})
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
