import base64
import concurrent.futures
import tempfile
import time
import unittest
from pathlib import Path
import accounts


class TOTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=accounts.Store(Path(self.tmp.name)/'state')
        self.password='owner-password-long'
        self.store.bootstrap('owner',self.password)
        self.now=int(time.time()//30)*30+1
        self.token=self.store.login('owner',self.password,now=self.now)
    def tearDown(self):
        self.tmp.cleanup()
    def enroll(self):
        other=self.store.login('owner',self.password,now=self.now)
        data=self.store.factor_begin(self.token,self.password,now=self.now)
        secret=base64.b32decode(data['secret'])
        code=accounts.totp_code(secret,self.now//30)
        with self.assertRaises(PermissionError):self.store.factor_confirm(other,code,now=self.now)
        codes=self.store.factor_confirm(self.token,code,now=self.now)['recovery_codes']
        self.assertEqual(len(set(codes)),10)
        self.assertIsNone(self.store.session(other,now=self.now))
        return secret,codes

    def test_rfc_vectors(self):
        for when,expected in [(59,'94287082'),(1111111109,'07081804'),(1111111111,'14050471'),(1234567890,'89005924'),(2000000000,'69279037'),(20000000000,'65353130')]:
            self.assertEqual(accounts.totp_code(b'12345678901234567890',when//30,8),expected)

    def test_enrollment_replay_and_recovery(self):
        secret,codes=self.enroll()
        with self.assertRaises(accounts.FactorRequired):self.store.login('owner',self.password,now=self.now)
        self.assertIsNone(self.store.login('owner',self.password,now=self.now,code=accounts.totp_code(secret,self.now//30)))
        next_time=self.now+30
        code=accounts.totp_code(secret,next_time//30)
        self.assertIsNotNone(self.store.login('owner',self.password,now=next_time,code=code))
        self.assertIsNone(self.store.login('owner',self.password,now=next_time,code=code))
        self.assertIsNotNone(self.store.login('owner',self.password,now=next_time,code=codes[0]))
        self.assertIsNone(self.store.login('owner',self.password,now=next_time,code=codes[0]))
        self.assertEqual(self.store.factor_status(self.token,now=next_time)['recovery_remaining'],9)
        with self.store.db() as c:
            rows=c.execute('SELECT digest FROM recovery_codes').fetchall()
            self.assertTrue(all(len(r[0])==32 for r in rows))
            self.assertNotIn(codes[1].encode(),self.store.path.read_bytes())
        migrated=accounts.Store(self.store.directory)
        self.assertTrue(migrated.factor_status(self.token,now=next_time)['enabled'])
        with self.assertRaises(accounts.FactorRequired):migrated.login('owner',self.password,now=next_time)

    def test_expiry_and_management(self):
        data=self.store.factor_begin(self.token,self.password,now=self.now)
        secret=base64.b32decode(data['secret'])
        with self.assertRaises(PermissionError):
            self.store.factor_confirm(self.token,accounts.totp_code(secret,(self.now+300)//30),now=self.now+300)
        secret,codes=self.enroll()
        with self.assertRaises(PermissionError):self.store.factor_manage(self.token,self.password,'',now=self.now)
        with self.assertRaises(PermissionError):self.store.factor_manage(self.token,'wrong-password-long',codes[0],now=self.now)
        new=self.store.factor_manage(self.token,self.password,codes[0],now=self.now)['recovery_codes']
        self.assertIsNone(self.store.login('owner',self.password,now=self.now,code=codes[1]))
        self.assertTrue(self.store.factor_manage(self.token,self.password,new[0],disable=True,now=self.now)=={'enabled':False})
        self.assertIsNotNone(self.store.login('owner',self.password,now=self.now))

    def test_atomic_recovery_and_persistent_throttle(self):
        secret,codes=self.enroll()
        def login(_):return self.store.login('owner',self.password,now=self.now,code=codes[0])
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(login,range(2))),1)
        for _ in range(4):self.assertIsNone(self.store.login('owner',self.password,now=self.now,code='invalid'))
        reopened=accounts.Store(self.store.directory)
        self.assertIsNone(reopened.login('owner',self.password,now=self.now+30,code=codes[1]))
        self.assertIsNotNone(reopened.login('owner',self.password,now=self.now+300,code=codes[1]))

    def test_password_change_requires_factor(self):
        _,codes=self.enroll()
        with self.assertRaises(PermissionError):self.store.change_password(self.token,self.password,'new-password-long')
        self.store.change_password(self.token,self.password,'new-password-long',codes[0])
        self.assertIsNone(self.store.session(self.token))
        with self.assertRaises(accounts.FactorRequired):self.store.login('owner','new-password-long')
        self.assertIsNotNone(self.store.login('owner','new-password-long',code=codes[1]))
