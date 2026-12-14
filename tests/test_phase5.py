import hashlib, json, tempfile, unittest
from pathlib import Path
import db
from auth import authenticate, configure_users, session_identity, revoke, demo_credentials
from app import record_telemetry, full_case, now
from agent import GroqProvider

class Phase5Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();db.DB_PATH=Path(self.tmp.name)/'auth.sqlite';db.init_db();self.c=db.connect();self.addCleanup(self.c.close);self.addCleanup(self.tmp.cleanup)
    def test_login_hashes_password_and_returns_server_side_session(self):
        configure_users(self.c,json.dumps({'eng':{'name':'Engineer','role':'engineer','password':'a-long-test-password'}}))
        stored=self.c.execute('SELECT password_hash FROM users WHERE username=?',('eng',)).fetchone()['password_hash']
        self.assertNotIn('a-long-test-password',stored)
        session=authenticate(self.c,'eng','a-long-test-password');self.assertEqual(session['role'],'engineer')
        identity=session_identity(self.c,session['token']);self.assertEqual(identity['username'],'eng')
        revoke(self.c,session['token']);self.assertIsNone(session_identity(self.c,session['token']))
    def test_invalid_accounts_and_weak_password_configuration_are_rejected(self):
        with self.assertRaises(ValueError):configure_users(self.c,'{"user":{"role":"admin","password":"short"}}')
        self.assertIsNone(authenticate(self.c,'missing','wrong'))
    def test_visible_demo_credentials_are_opt_in_and_work_for_each_role(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{},clear=True):
            configure_users(self.c,'{}')
            self.assertEqual(demo_credentials(),[])
            self.assertIsNone(authenticate(self.c,'requester.test','Test-Requester-2026!'))
        with patch.dict(os.environ,{'RESOLVEDESK_DEMO_AUTH':'1'}):
            configure_users(self.c,'{}')
            accounts=demo_credentials()
            self.assertEqual({item['role'] for item in accounts},{'requester','product','engineer','admin'})
            for account in accounts:
                session=authenticate(self.c,account['username'],account['password'])
                self.assertEqual(session['role'],account['role'])
    def test_model_and_tool_telemetry_are_persisted_for_case(self):
        t=now();self.c.execute("INSERT INTO cases(id,title,description,kind,status,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)",('telemetry','Telemetry case','A test case','bug','investigating',.7,'reason',0,t,t))
        record_telemetry(self.c,'telemetry',{'provider':'groq','model':'test-model','latency_ms':50,'model_calls':[{'latency_ms':25,'input_tokens':20,'output_tokens':10,'error':None}],'tool_trace':[{'name':'search_knowledge','latency_ms':5,'result':{'ok':True}}]})
        case=full_case(self.c,'telemetry');self.assertEqual([x['kind'] for x in case['telemetry']],['model','tool'])
        model=case['telemetry'][0];self.assertEqual(model['input_tokens'],20);self.assertIsNone(model['cost_usd'])
    def test_live_provider_default_model_is_swappable_by_environment(self):
        import os
        import agent
        previous_key=os.environ.get('LLM_API_KEY');old_model=agent.MODEL;os.environ['LLM_API_KEY']='test-key';agent.MODEL='test-provider-model'
        try:self.assertEqual(GroqProvider().model,'test-provider-model')
        finally:
            agent.MODEL=old_model
            if previous_key is None:os.environ.pop('LLM_API_KEY',None)
            else:os.environ['LLM_API_KEY']=previous_key

if __name__=='__main__':unittest.main()
