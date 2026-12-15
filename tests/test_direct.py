import socket, struct, threading, unittest
import direct
class Protocol(unittest.TestCase):
    def setUp(self):
        self.a,self.b=socket.socketpair(); self.stop=threading.Event()
    def tearDown(self):
        self.a.close();self.b.close()
    def packet(self,flags,data,video=True):
        self.a.sendall(struct.pack('!QI',flags,len(data))+data)
        return direct.read_packet(self.b,self.stop,video)
    def test_video(self):
        self.assertEqual(self.packet(direct.CONFIG,b'sps'),(direct.VIDEO_CONFIG,0,b'sps'))
        self.assertEqual(self.packet(direct.KEY|123,b'idr'),(direct.VIDEO_KEY,123,b'idr'))
        self.assertEqual(self.packet(456,b'p'),(direct.VIDEO_DELTA,456,b'p'))
    def test_session(self):
        self.a.sendall(struct.pack('!III',0x80000000,1280,720))
        self.assertEqual(direct.read_packet(self.b,self.stop,True),(direct.SIZE,0,struct.pack('!II',1280,720)))
    def test_audio(self):
        self.assertEqual(self.packet(direct.CONFIG,b'asc',False),(direct.AUDIO_CONFIG,0,b'asc'))
        self.assertEqual(self.packet(42,b'aac',False),(direct.AUDIO_DATA,42,b'aac'))
    def test_invalid_length(self):
        self.a.sendall(struct.pack('!QI',0,direct.MAX_PACKET+1))
        with self.assertRaises(ValueError):direct.read_packet(self.b,self.stop,True)
    def test_wire(self):
        self.assertEqual(direct.pack(2,42,b'abc'),struct.pack('!BQI',2,42,3)+b'abc')
    def test_args(self):
        a=direct.server_args('192.168.1.3:5555','01234567',(1280,30,'4M'),True)
        self.assertIn('tunnel_forward=true',a);self.assertIn('audio_codec=aac',a)
        self.assertIn('control=false',a);self.assertIn('video_bit_rate=4000000',a)
