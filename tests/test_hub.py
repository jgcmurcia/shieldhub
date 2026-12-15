import base64, http.client, json, os, ssl, tempfile, threading, unittest
from pathlib import Path
import app
from unittest.mock import patch, Mock

class TestHub(unittest.TestCase):
    def setUp(self):
        self.hub=app.Hub('192.168.1.100:5555','https://shield.example.invalid','x'*32)
        self.s=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler); self.s.hub=self.hub
        self.t=threading.Thread(target=self.s.serve_forever); self.t.start()
        self.headers={'Authorization':self.hub.auth,'Origin':self.hub.origin,'X-Shield-Control':'1','Content-Type':'application/json'}
    def tearDown(self): self.s.shutdown(); self.s.server_close(); self.t.join()
    def req(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=3); c.request(method,path,json.dumps(body) if body is not None else None,headers or {}); r=c.getresponse(); out=r.status,r.read(); c.close(); return out
    def test_auth(self):
        self.assertEqual(self.req('GET','/health')[0],200)
        self.assertEqual(self.req('GET','/')[0],401)
        self.assertEqual(self.req('GET','/',headers=self.headers)[0],200)
    def test_auth_rate(self):
        for _ in range(20): self.assertEqual(self.req('GET','/')[0],401)
        self.assertEqual(self.req('GET','/')[0],429)
        self.assertEqual(self.req('GET','/',headers=self.headers)[0],200)
    def test_csrf(self): self.assertEqual(self.req('POST','/api/key',{'key':'up'},{**self.headers,'Origin':'https://evil.invalid'})[0],403)
    def test_injection(self):
        self.assertEqual(self.req('POST','/api/key',{'key':'up; id'},self.headers)[0],400)
        self.assertEqual(self.req('POST','/api/key',{'key':[]},self.headers)[0],400)
        self.assertEqual(self.req('GET','/media/../../etc/passwd',headers=self.headers)[0],404)
    def test_leases(self):
        x='a'*32; y='b'*32
        self.assertEqual(self.req('POST','/api/lease',{'client':x,'profile':'1080'},self.headers)[0],200)
        self.assertTrue(self.hub.active())
        self.assertEqual(self.req('POST','/api/lease',{'client':y,'profile':'480'},self.headers)[0],409)
        self.assertEqual(self.req('POST','/api/stop',{'client':x},self.headers)[0],200)
        self.assertFalse(self.hub.active())
    def test_key(self):
        from subprocess import CompletedProcess
        with patch.object(self.hub,'connect',return_value=True),patch.object(self.hub,'adb',return_value=CompletedProcess([],0)) as adb:
            self.assertEqual(self.req('POST','/api/key',{'key':'up','long':True},self.headers)[0],200)
            adb.assert_called_once_with('-s',self.hub.device,'shell','input','keyevent','--longpress','19')
    def test_config(self):
        for host in ['8.8.8.8:5555','127.0.0.1:5555','192.168.1.1:0','bad:5555']:
            with self.assertRaises(ValueError): app.device_address(host)
        with self.assertRaises(ValueError): app.origin_address('http://shield.invalid')
    def test_pipeline_arguments(self):
        c=app.scrcpy_command(self.hub.device,'1080-60',Path('/tmp/a')); self.assertIn('--audio-codec=aac',c);self.assertIn('--max-fps=60',c)
        self.assertIn('copy',app.ffmpeg_command(Path('/tmp/a'),Path('/tmp/b')))

    def test_audio_modes(self):
        x='a'*32; y='b'*32
        self.assertEqual(self.req('POST','/api/lease',{'client':x,'audio':'off'},self.headers)[0],200)
        self.assertEqual(self.hub.audio_mode,'off')
        self.assertIn('--no-audio',app.scrcpy_command(self.hub.device,'720',Path('/tmp/a'),False))
        self.assertNotIn('--audio-codec=aac',app.scrcpy_command(self.hub.device,'720',Path('/tmp/a'),False))
        self.assertEqual(self.req('POST','/api/lease',{'client':y,'audio':'aac'},self.headers)[0],409)
        for value in ([], 'other', 3):
            self.assertEqual(self.req('POST','/api/lease',{'client':x,'audio':value},self.headers)[0],400)
        self.assertEqual(self.req('POST','/api/lease',{'client':x,'audio':'aac'},self.headers)[0],200)
        self.assertEqual(self.hub.audio_mode,'aac')

    def test_reply_client_disconnect(self):
        for stage in ('end_headers','write'):
            for exc in (ssl.SSLEOFError, ssl.SSLZeroReturnError, BrokenPipeError, ConnectionResetError, TimeoutError):
                with self.subTest(stage=stage,error=exc.__name__):
                    handler=Mock()
                    handler.close_connection=False
                    target=handler.end_headers if stage=='end_headers' else handler.wfile.write
                    target.side_effect=exc('client closed')
                    app.Handler.reply(handler,200,b'segment','video/mp2t')
                    self.assertTrue(handler.close_connection)
        # Unexpected SSL faults must remain visible rather than being swallowed.
        handler=Mock()
        handler.wfile.write.side_effect=ssl.SSLError('unexpected SSL failure')
        with self.assertRaises(ssl.SSLError):
            app.Handler.reply(handler,200,b'segment','video/mp2t')
        self.assertEqual(self.req('GET','/health')[0],200)

    def test_wake_key(self):
        from subprocess import CompletedProcess
        with patch.object(self.hub,'connect',return_value=True),patch.object(self.hub,'adb',return_value=CompletedProcess([],0)) as adb:
            self.assertEqual(self.req('POST','/api/key',{'key':'wake','long':False},self.headers)[0],200)
            adb.assert_called_once_with('-s',self.hub.device,'shell','input','keyevent','224')
        self.assertEqual(self.req('POST','/api/key',{'key':'wake'},{} )[0],401)
        self.assertEqual(self.req('POST','/api/key',{'key':'wake'},{**self.headers,'Origin':'https://evil.invalid'})[0],403)
