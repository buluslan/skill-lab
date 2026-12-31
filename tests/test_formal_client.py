"""Required public CI tests, all transport and identity replies synthetic."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import formal_client as c


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.calls=[];self.subject='a'*64;self.transport_failure=False
    def tearDown(self):self.tmp.cleanup()
    def transport(self,action,body=None,token=None):
        self.calls.append((action,body))
        if action=='config':return {'protocol':1,'origin':c.ORIGIN,'github_client_id':'synthetic-client'}
        if action=='login':return {'subject':self.subject,'token':'s'*43,'expires_in':900}
        if action in ('apply','recover'):
            if self.transport_failure:raise ValueError('synthetic_response_lost')
            return {'request_id':'same-original','token':'t'*43,'expires_in':900}
        if action=='status':return {'github':'waiting','group':'pending','private_extra':'not-public'}
        if action=='confirm':return {'bound':True}
        if action=='submit':return {'submitted':True}
        raise AssertionError('unexpected_route')
    def run_client(self,action,**kw):
        return c.run(action,self.root,transport=self.transport,authenticate=lambda _: 'synthetic-provider',clock=lambda:1000,**kw)
    def login(self):return self.run_client('login',submission=lambda:dict(number='7',nickname='synthetic'))
    def test_same_account_recovers_original_and_never_saves_provider(self):
        self.login();self.login()
        self.assertEqual([a for a,_ in self.calls].count('apply'),1)
        self.assertEqual([a for a,_ in self.calls].count('recover'),1)
        self.assertNotIn('synthetic-provider',(self.root/'formal-session.json').read_text())
        self.assertEqual((self.root/'formal-session.json').stat().st_mode&0o777,0o600)
    def test_changed_account_cannot_recover(self):
        self.login();self.subject='b'*64
        with self.assertRaises(ValueError):self.login()
        self.assertEqual([a for a,_ in self.calls].count('recover'),0)
    def test_response_loss_preserves_original_submission(self):
        self.transport_failure=True
        with self.assertRaises(ValueError):self.login()
        self.transport_failure=False
        self.run_client('login',submission=lambda:self.fail('must reuse pending fields'))
        applications=[b for a,b in self.calls if a=='apply']
        self.assertEqual(applications,[dict(number='7',nickname='synthetic')]*2)
    def test_confirmation_requires_human_and_status_is_minimal(self):
        self.login()
        with self.assertRaises(ValueError):self.run_client('confirm')
        self.assertEqual(self.run_client('confirm',confirm=True),{'bound':True})
        self.assertEqual(self.run_client('status'),{'github':'waiting','group':'pending'})
    def test_expired_session_never_calls_status(self):
        with self.assertRaisesRegex(ValueError, '^personal_session_missing$'):
            self.run_client('status')
        self.login()
        with self.assertRaises(ValueError) as expired:
            c.run('status',self.root,transport=self.transport,clock=lambda:2000)
        self.assertIsInstance(expired.exception, c.SessionExpired)
        self.assertNotIn('status',[a for a,_ in self.calls])
    def test_wrong_service_metadata_rejected_before_authentication(self):
        with self.assertRaises(ValueError):
            c.run('login',self.root,transport=lambda *a: {'protocol':1,'origin':'https://wrong.invalid','github_client_id':'x'},
                  authenticate=lambda _:self.fail('must not authenticate'))
