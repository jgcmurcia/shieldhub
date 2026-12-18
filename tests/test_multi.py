import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess
import accounts
import multi
import app

class MultiHTTP(unittest.TestCase):
    def setUp(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.store=accounts.Store(Path(cls.tmp.name)/'state')
        cls.store.bootstrap('shield','owner-password-long')
        cls.hub=multi.MultiHub('192.168.1.100:5555','https://shield.example.invalid',cls.store)
        cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),multi.MultiHandler)
        cls.server.hub=cls.hub
        cls.thread=threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    def tearDown(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()

    def request(self,method,path,body=None,cookie=None,headers=None):
        h={'Origin':self.hub.origin,'X-Shield-Control':'1','Content-Type':'application/json'}
        if cookie:h['Cookie']=cookie
        if headers:h.update(headers)
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            c.request(method,path,json.dumps(body) if body is not None else None,h)
            r=c.getresponse()
            return r.status,r.read(),dict(r.getheaders())
        finally:c.close()

    def login(self,name,password):
        status,body,h=self.request('POST','/api/login',{'name':name,'password':password})
        self.assertEqual(status,200,body)
        raw=h['Set-Cookie']
        for flag in ('Secure','HttpOnly','SameSite=Strict','Path=/'):
            self.assertIn(flag,raw)
        return raw.split(';')[0]

    def test_end_to_end_permissions_and_revocation(self):
        self.assertEqual(self.request('GET','/api/me')[0],401)
        self.assertEqual(self.request('GET','/api/me',headers={'Authorization':self.hub.auth})[0],401)
        self.assertIn(b'loginForm',self.request('GET','/')[1])
        self.assertEqual(self.request('POST','/api/login',{'name':'shield','password':'owner-password-long'},headers={'Origin':'https://evil.invalid'})[0],403)
        owner=self.login('shield','owner-password-long')
        self.assertIn(b'accountPanel',self.request('GET','/',cookie=owner)[1])
        user={'name':'family','password':'family-password-long','role':'user','permissions':['view','control']}
        self.assertEqual(self.request('POST','/api/users/create',user,owner)[0],201)
        family=self.login('family','family-password-long')
        self.assertEqual(self.request('GET','/api/users',cookie=family)[0],403)
        self.assertEqual(self.request('POST','/api/users/create',user,family)[0],403)
        self.assertEqual(self.request('POST','/api/key',{'key':'up'},family)[0],403)
        self.assertEqual(self.request('POST','/api/direct',{'profile':'1080-60','audio':'aac'},family)[0],403)
        self.assertEqual(self.request('POST','/api/lease',{'client':'a'*32,'audio':'off','start':True},family)[0],200)
        self.assertEqual(self.request('POST','/api/stop',{'client':'a'*32},family)[0],200)
        self.assertEqual(self.request('GET','/media/'+'a'*16+'/live.m3u8',cookie=family)[0],403)
        with patch.object(self.hub,'connect',return_value=True),patch.object(self.hub,'adb',return_value=CompletedProcess([],0)) as adb:
            self.assertEqual(self.request('POST','/api/key',{'key':'wake'},owner)[0],200)
            adb.assert_called_once_with('-s',self.hub.device,'shell','input','keyevent','224')
        self.assertEqual(self.request('POST','/api/logout',{},owner)[0],200)
        self.assertEqual(self.request('GET','/api/me',cookie=owner)[0],401)
        self.hub.lastkey=0
        with patch.object(self.hub,'connect',return_value=True),patch.object(self.hub,'adb',return_value=CompletedProcess([],0)):
            self.assertEqual(self.request('POST','/api/key',{'key':'up'},family)[0],200)
        self.assertEqual(self.request('POST','/api/key',{'key':'wake'},family)[0],403)
        owner=self.login('shield','owner-password-long')
        users=json.loads(self.request('GET','/api/users',cookie=owner)[1])['users']
        fid=next(u['id'] for u in users if u['name']=='family')
        self.assertEqual(self.request('POST','/api/users/edit',{'id':fid,'role':'user','permissions':['view'],'enabled':False},owner)[0],200)
        self.assertEqual(self.request('GET','/api/me',cookie=family)[0],401)
        self.assertEqual(self.request('POST','/api/login',{'name':'family','password':'family-password-long'})[0],401)
        self.assertEqual(self.request('POST','/api/password',{'old':'owner-password-long','new':'new-owner-password-long'},owner)[0],200)
        self.assertEqual(self.request('GET','/api/me',cookie=owner)[0],401)
        self.login('shield','new-owner-password-long')

    def test_totp_http(self):
        import base64,time
        owner=self.login('shield','owner-password-long')
        status,body,_=self.request('POST','/api/users/create',{'name':'tester','password':'tester-password-long','role':'guest','permissions':['view']},owner)
        self.assertEqual(status,201)
        guest=self.login('tester','tester-password-long')
        status,body,_=self.request('POST','/api/totp/begin',{'password':'tester-password-long'},guest)
        self.assertEqual(status,200)
        secret=base64.b32decode(json.loads(body)['secret'])
        code=accounts.totp_code(secret,int(time.time()//30))
        status,body,_=self.request('POST','/api/totp/confirm',{'code':code},guest)
        self.assertEqual(status,200)
        codes=json.loads(body)['recovery_codes']
        status,body,headers=self.request('POST','/api/login',{'name':'tester','password':'tester-password-long'})
        self.assertEqual(status,428)
        self.assertTrue(json.loads(body)['factor_required'])
        self.assertNotIn('Set-Cookie',headers)
        status,body,headers=self.request('POST','/api/login',{'name':'tester','password':'tester-password-long','code':codes[0]})
        self.assertEqual(status,200)
        self.assertIn('Set-Cookie',headers)
        self.assertEqual(self.request('GET','/api/totp',cookie=guest)[0],200)
        self.assertEqual(self.request('GET','/api/totp')[0],401)
        self.assertEqual(self.request('POST','/api/totp/disable',{'password':'tester-password-long','code':codes[1]},guest,headers={'Origin':'https://evil.invalid'})[0],403)
        self.assertEqual(self.request('POST','/api/totp/disable',{'password':'tester-password-long','code':codes[1]},guest)[0],200)
