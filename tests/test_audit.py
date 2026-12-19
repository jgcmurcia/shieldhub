import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import accounts


class Audit(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=accounts.Store(Path(self.tmp.name)/'state')
        self.store.bootstrap('owner','owner-password-long')
        self.owner=self.store.login('owner','owner-password-long')
        self.uid=self.store.create_user(self.owner,'family','family-password-long','guest')
        self.guest=self.store.login('family','family-password-long')
        self.aid=self.store.create_user(self.owner,'admin','admin-password-long','admin')
        self.admin=self.store.login('admin','admin-password-long')
    def tearDown(self):
        self.tmp.cleanup()
    def test_scopes_and_anonymous_attempt(self):
        self.store.login('never-save-this-username','wrong-secret-password')
        all_rows=self.store.audit(self.owner)
        self.assertEqual(all_rows['scope'],'all')
        failed=self.store.audit(self.owner,'login','denied')['events']
        self.assertEqual(len(failed),1)
        self.assertIsNone(failed[0]['actor_name'])
        self.assertIsNone(failed[0]['target'])
        self.assertNotIn('wrong-secret-password',json.dumps(all_rows))
        self.assertNotIn('never-save-this-username',json.dumps(all_rows))
        self.assertNotIn(self.owner,json.dumps(all_rows))
        for token,name in ((self.guest,'family'),(self.admin,'admin')):
            data=self.store.audit(token)
            self.assertEqual(data['scope'],'own')
            self.assertTrue(data['events'])
            self.assertTrue(all(r['actor_name']==name for r in data['events']))
            self.assertEqual(self.store.audit(token,'login','denied')['events'],[])
        with self.assertRaises(PermissionError):self.store.audit('invalid')
        self.store.revoke_user(self.owner,self.uid)
        with self.assertRaises(PermissionError):self.store.audit(self.guest)
    def test_pagination_filters_retention_and_sampling(self):
        now=time.time()
        actor=self.store.session(self.owner)
        with patch.object(accounts,'AUDIT_MAX',55):
            for _ in range(60):self.store.audit_event('remote',actor,now=now)
            rows=self.store.audit(self.owner,event='remote',now=now)
            self.assertEqual(len(rows['events']),50)
            tail=self.store.audit(self.owner,event='remote',before=rows['next'],now=now)
            self.assertEqual(len(tail['events']),5)
            self.assertFalse(set(r['id'] for r in rows['events']) & set(r['id'] for r in tail['events']))
            self.assertIsNone(tail['next'])
            self.store.audit_event('wake',actor,interval=60,now=now)
            self.store.audit_event('wake',actor,interval=60,now=now+1)
            self.assertEqual(len(self.store.audit(self.owner,event='wake',now=now+1)['events']),1)
            self.store.audit_event('power',actor,now=now-accounts.AUDIT_TTL-10)
            self.assertEqual(self.store.audit(self.owner,event='power',now=now)['events'],[])
            self.store.audit_event('wake',actor,now=now+1)
            with self.store.db() as c:
                self.assertLessEqual(c.execute('SELECT COUNT(*) FROM audit').fetchone()[0],55)
                self.assertFalse(c.execute("SELECT 1 FROM audit WHERE event='power'").fetchone())
        for kwargs in ({'event':'bad'},{'outcome':'bad'},{'before':0},{'before':2**63},{'before':True}):
            with self.assertRaises(ValueError):self.store.audit(self.owner,**kwargs)
    def test_migration_and_transaction(self):
        with self.store.db() as c:c.execute('DROP TABLE audit')
        migrated=accounts.Store(self.store.directory)
        self.assertEqual(migrated.session(self.guest)['id'],self.uid)
        self.assertEqual(migrated.audit(self.owner)['events'],[])
        migrated.set_private(self.owner,True)
        migrated.set_private(self.owner,True)
        self.assertEqual(len(migrated.audit(self.owner,'privacy_on')['events']),1)
        # Failed insert rolls back the associated account/privacy mutation.
        with migrated.db() as c:
            c.execute("CREATE TRIGGER broken_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'test'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):migrated.set_private(self.owner,False)
        self.assertTrue(migrated.private())
