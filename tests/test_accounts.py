import tempfile, unittest
from pathlib import Path
import accounts
class Accounts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=accounts.Store(Path(self.tmp.name)/'state')
        self.store.bootstrap('owner','owner-password-long')
        self.owner=self.store.login('owner','owner-password-long',now=100)
    def tearDown(self): self.tmp.cleanup()
    def test_password_and_token_not_stored(self):
        self.assertIsNotNone(self.owner)
        with self.store.db() as c:
            self.assertNotIn(b'owner-password-long',c.execute('SELECT password FROM users').fetchone()[0])
            self.assertEqual(c.execute('SELECT token FROM sessions').fetchone()[0],accounts.token_hash(self.owner))
        self.assertIsNone(self.store.login('owner','wrong-password-long',now=101))
        self.assertIsNone(self.store.session(self.owner,now=100+accounts.TOKEN_TTL))
    def test_bootstrap_once(self):
        with self.assertRaises(PermissionError): self.store.bootstrap('another','another-password-long')
    def test_priority_and_expiry(self):
        self.store.create_user(self.owner,'family','family-password-long','user',now=101)
        user=self.store.login('family','family-password-long',now=102)
        self.assertEqual(self.store.controller(now=102)['name'],'owner')
        self.assertFalse(self.store.can_control(user,now=102))
        self.assertTrue(self.store.can_control(self.owner,now=102))
        self.store.session(user,now=131,touch=True)
        self.assertEqual(self.store.controller(now=131)['name'],'family')
        self.assertTrue(self.store.can_control(user,now=131))
        self.assertFalse(self.store.can_control(user,'power',now=131))
        self.store.session(self.owner,now=132,touch=True)
        self.assertEqual(self.store.controller(now=132)['name'],'owner')
    def test_revoke_and_no_escalation(self):
        aid=self.store.create_user(self.owner,'admin','admin-password-long','admin',now=101)
        admin=self.store.login('admin','admin-password-long',now=102)
        with self.assertRaises(PermissionError): self.store.create_user(admin,'other','other-password-long','owner',now=102)
        with self.assertRaises(PermissionError): self.store.create_user(admin,'other','other-password-long','user',{'security'},now=102)
        self.store.disable_user(self.owner,aid,now=103)
        self.assertIsNone(self.store.session(admin,now=104))
        self.assertIsNone(self.store.login('admin','admin-password-long',now=104))
    def test_logout_and_guest(self):
        self.store.create_user(self.owner,'guest','guest-password-long','guest',now=101)
        guest=self.store.login('guest','guest-password-long',now=102)
        self.store.logout(self.owner)
        self.assertIsNone(self.store.session(self.owner,now=103))
        self.assertIsNone(self.store.controller(now=103))
        self.assertFalse(self.store.can_control(guest,now=103))
    def test_existing_database_migrates_without_losing_users_or_sessions(self):
        uid=self.store.create_user(self.owner,'family','family-password-long','user',now=101)
        user=self.store.login('family','family-password-long',now=102)
        # Reproduce alpha.3 schema: private-mode table did not yet exist.
        with self.store.db() as c:c.execute('DROP TABLE privacy')
        migrated=accounts.Store(self.store.directory)
        self.assertFalse(migrated.private())
        self.assertEqual(migrated.session(user,now=103)['id'],uid)
        self.assertEqual(migrated.session(self.owner,now=103)['role'],'owner')
