import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import db
from agent import run_agent, dispatch_tool, TOOL_SCHEMAS

class AgentLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db.DB_PATH=Path(self.tmp.name)/'state.sqlite3'; db.init_db()
        self.c=db.connect(); self.addCleanup(self.c.close); self.addCleanup(self.tmp.cleanup)

    def test_missing_provider_is_explicitly_degraded_and_returns_structured_state(self):
        with patch.dict(os.environ, {}, clear=True):
            result=run_agent(self.c, 'case-1', 'WhatsApp messages are not received by customers.', [], 'requester')
        self.assertEqual(result['provider'],'degraded')
        self.assertIn('facts',result['state']); self.assertIn('open_questions',result['state'])
        self.assertEqual(result['classification']['kind'],'bug')

    def test_unavailable_contradiction_detector_requires_human_review(self):
        from agent import detect_stakeholder_conflict
        with patch('agent.make_provider',side_effect=RuntimeError('offline')):
            result=detect_stakeholder_conflict([{'stakeholder':'Ops','position':'Allow exports for supervisors.'},{'stakeholder':'Risk','position':'Exports must remain disabled for supervisors.'}])
        self.assertEqual(result['status'],'needs_human_review')
        self.assertTrue(result['conflict'])

    def test_stakeholder_contradiction_uses_model_result(self):
        from agent import detect_stakeholder_conflict
        class Provider:
            def complete(self,messages,tools):return {'final':{'conflict':True,'rationale':'Both statements address supervisor export access and require opposite outcomes.'}}
        with patch('agent.make_provider',return_value=Provider()):
            result=detect_stakeholder_conflict([{'stakeholder':'Ops','position':'Allow exports for supervisors.'},{'stakeholder':'Risk','position':'Exports must remain disabled for supervisors.'}])
        self.assertEqual(result['status'],'conflict');self.assertTrue(result['conflict'])

    def test_after_hours_classification_stays_configuration_without_code_policy_mismatch(self):
        class Provider:
            def complete(self,messages,tools):return {'final':{'kind':'bug','confidence':.96,'rationale':'The user asked for a fix.','sufficient_context':True,'question':'','facts':[],'assumptions':[],'open_questions':[],'decisions':[]}}
        with patch('agent.make_provider',return_value=Provider()):
            result=run_agent(self.c,'after-hours','Agents are blocked from calling at 7 PM.',[],'requester')
        self.assertEqual(result['classification']['kind'],'configuration')

    def test_after_hours_becomes_bug_only_when_tool_evidence_conflicts_with_policy(self):
        class Provider:
            def __init__(self):self.n=0
            def complete(self,messages,tools):
                self.n+=1
                if self.n==1:return {'tool_calls':[{'id':'evidence','name':'call_api','arguments':{'method':'GET','path':'/calls/allowed','query':{}}}]}
                return {'final':{'kind':'bug','confidence':.9,'rationale':'The sandbox allowed policy through 21:00 but rejected the 19:05 request.','sufficient_context':True,'question':'','facts':[],'assumptions':[],'open_questions':[],'decisions':[]}}
        provider=Provider()
        with patch('agent.make_provider',return_value=provider),patch('agent.dispatch_tool',return_value={'ok':True,'response':{'allowed':False,'local_time':'2026-06-01T19:05:00+05:30','policy_end_hour':21}}):
            result=run_agent(self.c,'after-hours-mismatch','Agents are blocked from calls at 7 PM.',[],'requester')
        self.assertEqual(result['classification']['kind'],'bug')

    def test_tool_call_loop_executes_and_returns_provider_result(self):
        class Provider:
            def __init__(self): self.n=0
            def complete(self,messages,tools):
                self.n+=1
                if self.n==1:return {'tool_calls':[{'id':'c1','name':'search_knowledge','arguments':{'query':'calling policy'}}]}
                return {'final':{'kind':'configuration','confidence':.8,'rationale':'Policy evidence suggests configuration.','sufficient_context':False,'question':'Which customer segment is affected?','facts':[],'assumptions':[],'open_questions':['Which segment?'],'decisions':[]}}
        provider=Provider()
        with patch('agent.make_provider',return_value=provider):
            result=run_agent(self.c,'case-2','Agents cannot call after 7 PM.',[],'requester')
        self.assertEqual(result['provider'],'groq'); self.assertEqual(provider.n,2)
        self.assertTrue(any(x['name']=='search_knowledge' for x in result['tool_trace']))

    def test_tool_schema_contains_required_capabilities(self):
        names={x['function']['name'] for x in TOOL_SCHEMAS}
        self.assertEqual(names,{'ask_user','search_knowledge','find_similar_cases','search_logs','call_api','query_db','read_code','apply_patch','run_tests','update_prd','create_ticket','escalate'})

    def test_database_query_tool_rejects_mutation(self):
        result=dispatch_tool(self.c,'query_db',{'query':'DELETE FROM cases'},'engineer','case-3')
        self.assertFalse(result['ok'])
        self.assertEqual(self.c.execute("SELECT count(*) FROM cases").fetchone()[0],0)

    def test_requester_database_and_similar_case_tools_stay_within_owner_scope(self):
        from app import now
        for cid,owner in [('owned-case','alice'),('secret-case','bob')]:
            self.c.execute('INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(cid,cid,'Matching collection totals','bug','investigating',owner,.7,'reason',now(),now()))
        result=dispatch_tool(self.c,'query_db',{'table':'cases','case_id':'secret-case'},'requester','owned-case')
        self.assertEqual([row['id'] for row in result['rows']],['owned-case'])
        similar=dispatch_tool(self.c,'find_similar_cases',{'query':'Matching collection totals'},'requester','owned-case')
        self.assertEqual({row['id'] for row in similar['results']},{'owned-case'})
        self.c.execute("INSERT INTO knowledge(title,body,kind,source,created,case_id) VALUES(?,?,?,?,?,?)",('Private case note','matching collection detail','human_correction','bob',now(),'secret-case'))
        knowledge=dispatch_tool(self.c,'query_db',{'table':'knowledge','limit':20},'requester','owned-case')
        self.assertNotIn('Private case note',[row['title'] for row in knowledge['rows']])

    def test_patch_tool_is_denied_outside_engineer_role(self):
        result=dispatch_tool(self.c,'apply_patch',{'path':'sandbox/app.py','patch':'x'},'requester','case-4')
        self.assertFalse(result['ok']); self.assertIn('permission',result['error'].lower())
        engineer=dispatch_tool(self.c,'apply_patch',{'path':'application.py','content':'x'},'engineer','case-4')
        self.assertFalse(engineer['ok']); self.assertIn('capped sandbox repair',engineer['error'])

    def test_provider_failure_is_visible_and_does_not_drop_prior_facts(self):
        state={'facts':[{'text':'Affected cohort: west region','source':'requester'}], 'assumptions':[], 'open_questions':[], 'decisions':[], 'asked_questions':[], 'classification_history':[]}
        self.c.execute("INSERT INTO cases(id,title,description,kind,status,confidence,rationale,sufficient,structured_state,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",('case-5','T','Collection values are wrong','bug','clarifying',.7,'reason',0,json.dumps(state),1,1))
        with patch('agent.make_provider',side_effect=TimeoutError('provider timed out')):
            result=run_agent(self.c,'case-5','Collection values are wrong',[],'requester')
        self.assertEqual(result['provider'],'degraded')
        self.assertTrue(any('west region' in x['text'] for x in result['state']['facts']))
        self.assertIn('timed out',result['degraded_reason'])

    def test_tool_schemas_reject_arbitrary_query_and_role_gates_prd(self):
        result=dispatch_tool(self.c,'query_db',{'table':'sqlite_master'},'admin','case-6')
        self.assertFalse(result['ok'])
        result=dispatch_tool(self.c,'update_prd',{'problem':'new request'},'requester','missing')
        self.assertFalse(result['ok']); self.assertIn('permission',result['error'].lower())

if __name__=='__main__':unittest.main()
