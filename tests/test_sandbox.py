import json, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
import db
import sandbox
from sandbox import reproduce,run_tests,apply_replacement,diff_from_source,query_db
from agent import run_sandbox_resolution

class DisposableSandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old_work=sandbox.WORK_ROOT
        self.old_db=db.DB_PATH
        sandbox.WORK_ROOT=Path(self.tmp.name)/'copies'; self.case='sandbox-case'
        db.DB_PATH=Path(self.tmp.name)/'cases.sqlite3'; db.init_db(); self.c=db.connect()
        self.c.execute("INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(self.case,'Collection totals','Collection totals are lower than settled ledger values.','bug','investigating','tester',.8,'Unexpected totals',0,1,1))
        self.addCleanup(self.tmp.cleanup); self.addCleanup(setattr,db,'DB_PATH',self.old_db)
        self.addCleanup(setattr,sandbox,'WORK_ROOT',self.old_work); self.addCleanup(self.c.close)

    def test_reproduction_uses_real_api_and_records_the_timezone_defect(self):
        evidence=reproduce(self.case,'Collection totals are lower than ledger values.')
        self.assertEqual(evidence['observations'][0]['response']['total_cents'],13900)
        self.assertEqual(evidence['observations'][0]['expected_from_seeded_settled_rows_cents'],10400)
        self.assertFalse(evidence['baseline_tests']['ok'])
        self.assertTrue(evidence['logs']['entries'])
        self.assertIn('Copied sandbox_app only',evidence['safe_scope'])

    def test_sandbox_subprocess_environment_does_not_inherit_secrets(self):
        with patch.dict('os.environ',{'GROQ_API_KEY':'must-not-leak','LLM_API_KEY':'must-not-leak','AWS_SECRET_ACCESS_KEY':'must-not-leak','PATH':os.environ.get('PATH','')}):
            env=sandbox._sandbox_env()
        self.assertNotIn('GROQ_API_KEY',env);self.assertNotIn('LLM_API_KEY',env);self.assertNotIn('AWS_SECRET_ACCESS_KEY',env)
        self.assertIn('PYTHONDONTWRITEBYTECODE',env)

    def test_actual_tests_pass_after_correct_timezone_boundary_patch(self):
        sandbox.ensure_workspace(self.case,reset=True)
        path=sandbox.safe_file(self.case,'application.py'); source=path.read_text()
        old='''        # BUG: compares the UTC calendar date to the requested local date.\n        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND substr(settled_at,1,10)=?",(local_date,)).fetchone()'''
        fixed='''        zone=ZoneInfo(tz_name)\n        local_day=date.fromisoformat(local_date)\n        start=datetime.combine(local_day,time.min,tzinfo=zone).astimezone(timezone.utc)\n        end=datetime.combine(local_day+timedelta(days=1),time.min,tzinfo=zone).astimezone(timezone.utc)\n        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND settled_at>=? AND settled_at<?",(start.isoformat(),end.isoformat())).fetchone()'''
        self.assertIn(old,source)
        result=apply_replacement(self.case,'application.py',source.replace(old,fixed))
        self.assertTrue(result['changed']); self.assertIn('--- a/application.py',result['diff'])
        tests=run_tests(self.case)
        self.assertTrue(tests['ok'],tests['output'])
        api=sandbox.api_query(self.case,'GET','/collections/total',{'date':'2026-06-01','timezone':'Asia/Kolkata'})
        self.assertEqual(api['response']['total_cents'],10400)

    def test_naive_adjacent_utc_date_fix_fails_real_boundary_tests(self):
        sandbox.ensure_workspace(self.case,reset=True)
        path=sandbox.safe_file(self.case,'application.py'); source=path.read_text()
        old='''        # BUG: compares the UTC calendar date to the requested local date.\n        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND substr(settled_at,1,10)=?",(local_date,)).fetchone()'''
        naive='''        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND substr(settled_at,1,10) IN (date(?,'-1 day'),?)",(local_date,local_date)).fetchone()'''
        self.assertIn(old,source); apply_replacement(self.case,'application.py',source.replace(old,naive))
        result=run_tests(self.case)
        self.assertFalse(result['ok'])
        self.assertIn('test_local_day_collection_totals_use_timezone_boundaries',result['output'])
        self.assertIn('test_next_local_day_settlement_is_excluded',result['output'])

    def test_patch_scope_and_query_db_are_confined(self):
        sandbox.ensure_workspace(self.case,reset=True)
        result=apply_replacement(self.case,'tests/test_application.py','pass')
        self.assertFalse(result['ok'])
        with self.assertRaises(ValueError):sandbox.safe_file(self.case,'../../app.py')
        self.assertFalse(query_db(self.case,'sqlite_master')['ok'])

    def test_research_for_after_hours_uses_policy_driven_api(self):
        evidence=reproduce(self.case,'Agents cannot make calls after 7 PM.')
        observation=evidence['observations'][0]['response']
        self.assertFalse(observation['allowed']); self.assertEqual(observation['policy_end_hour'],19)

    def test_agent_patch_and_real_test_run_create_review_diff_only_in_copy(self):
        evidence=reproduce(self.case,'Collection totals are lower than settled ledger values.')
        state={'sandbox_investigation':evidence}; self.c.execute('UPDATE cases SET structured_state=? WHERE id=?',(json.dumps(state),self.case))
        target=sandbox.workdir(self.case); original=(sandbox.SOURCE/'application.py').read_text()
        copied=(target/'application.py').read_text()
        before='''        # BUG: compares the UTC calendar date to the requested local date.\n        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND substr(settled_at,1,10)=?",(local_date,)).fetchone()'''
        after='''        zone=ZoneInfo(tz_name)\n        local_day=date.fromisoformat(local_date)\n        start=datetime.combine(local_day,time.min,tzinfo=zone).astimezone(timezone.utc)\n        end=datetime.combine(local_day+timedelta(days=1),time.min,tzinfo=zone).astimezone(timezone.utc)\n        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND settled_at>=? AND settled_at<?",(start.isoformat(),end.isoformat())).fetchone()'''
        replacement=copied.replace(before,after); self.assertNotEqual(copied,replacement)
        class Provider:
            model='test-provider'
            def __init__(self):self.n=0
            def complete(self,messages,tools):
                self.n+=1
                if self.n==3:return {'final':{'root_cause':'The date filter uses the UTC calendar date instead of local-time UTC boundaries.','summary':'Convert local midnights to UTC and keep only settled rows.'}}
                name='apply_patch' if self.n==1 else 'run_tests'
                args={'path':'application.py','content':replacement} if self.n==1 else {'command':'python -m unittest discover -s tests -v'}
                call={'id':str(self.n),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}
                return {'tool_calls':[{'id':str(self.n),'name':name,'arguments':args}],'raw':{'role':'assistant','content':None,'tool_calls':[call]}}
        provider=Provider()
        with patch('agent.make_provider',return_value=provider):result=run_sandbox_resolution(self.c,self.case,'engineer')
        self.assertTrue(result['ok'],result)
        self.assertTrue(result['tests']['ok'])
        self.assertEqual(provider.n,3)
        self.assertEqual((sandbox.SOURCE/'application.py').read_text(),original)
        artifact=self.c.execute("SELECT payload,status FROM artifacts WHERE case_id=? AND kind='patch'",(self.case,)).fetchone()
        self.assertEqual(artifact['status'],'pending approval'); self.assertIn('--- a/sandbox_app/application.py',json.loads(artifact['payload'])['diff'])

    def test_failed_repairs_escalate_after_three_real_attempts(self):
        evidence=reproduce(self.case,'Collection totals are lower than settled ledger values.')
        self.c.execute('UPDATE cases SET structured_state=? WHERE id=?',(json.dumps({'sandbox_investigation':evidence}),self.case))
        original=(sandbox.workdir(self.case)/'application.py').read_text()
        class Provider:
            def __init__(self):self.n=0
            def complete(self,messages,tools):
                self.n+=1; patch_turn=self.n%2==1
                name='apply_patch' if patch_turn else 'run_tests'
                args={'path':'application.py','content':original+'\n# unsuccessful attempt '+str(self.n)+'\n'} if patch_turn else {'command':'python -m unittest discover -s tests -v'}
                call={'id':str(self.n),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}
                return {'tool_calls':[{'id':str(self.n),'name':name,'arguments':args}],'raw':{'role':'assistant','content':None,'tool_calls':[call]}}
        provider=Provider()
        with patch('agent.make_provider',return_value=provider):result=run_sandbox_resolution(self.c,self.case,'engineer')
        self.assertFalse(result['ok']); self.assertEqual(result['status'],'escalated')
        self.assertEqual(result['patch_attempts'],3); self.assertEqual(provider.n,6)
        state=json.loads(self.c.execute('SELECT structured_state FROM cases WHERE id=?',(self.case,)).fetchone()[0])
        self.assertEqual(len(state['sandbox_attempts']),3)
        self.assertTrue(all(x['test_result'] and not x['test_result']['ok'] for x in state['sandbox_attempts']))

if __name__=='__main__':unittest.main()
