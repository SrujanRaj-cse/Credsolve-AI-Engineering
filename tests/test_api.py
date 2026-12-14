import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import db
import sandbox
from app import Handler, validate_description, validate_message

class FakeHandler:
    def __init__(self, role): self.actor=role; self.result=None
    def role(self): return self.actor
    def user_id(self): return 'anonymous'
    def user_id(self): return 'anonymous'
    def require(self,allowed):
        if self.actor not in allowed: self.respond(403,{'error':'Role is not authorized for this action'}); return False
        return True
    def respond(self,status,data,headers=None): self.result=(status,data); return self.result

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old_sandbox_work=sandbox.WORK_ROOT
        sandbox.WORK_ROOT=Path(self.tmp.name)/'sandboxes'; self.addCleanup(setattr,sandbox,'WORK_ROOT',self.old_sandbox_work)
        db.DB_PATH=Path(self.tmp.name)/'test.sqlite3'; db.init_db()
        self.c=db.connect(); self.addCleanup(self.c.close); self.addCleanup(self.tmp.cleanup)
    def create_demo(self,slug):
        from app import SCENARIOS, now, event
        from engine import classify_request
        import uuid
        title,text=SCENARIOS[slug]; r=classify_request(text); cid=uuid.uuid4().hex[:10]
        self.c.execute('INSERT INTO cases(id,title,description,kind,status,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(cid,title,text,r['kind'],'investigating',r['confidence'],r['rationale'],int(r['sufficient_context']),now(),now()))
        return cid
    def action(self,cid,body,role='engineer'):
        h=FakeHandler(role); Handler.action(h,self.c,cid,body); return h.result
    def test_client_supplied_test_result_is_ignored_and_real_output_is_recorded(self):
        cid=self.create_demo('failed-fix'); status,data=self.action(cid,{'action':'run_tests','pass':False,'output':'made up'})
        self.assertEqual(status,200)
        state=db.row_dict(self.c.execute('SELECT * FROM cases WHERE id=?',(cid,)).fetchone())['structured_state']
        self.assertIn('sandbox_manual_test',state)
        self.assertNotIn('made up',state['sandbox_manual_test']['output'])
        self.assertEqual(state['sandbox_manual_test']['command'],'python -m unittest discover -s tests -v')
    def test_conflict_blocks_prd_approval_and_keeps_both_positions(self):
        cid=self.create_demo('conflict')
        from engine import merge_stakeholder_position
        s=merge_stakeholder_position([], 'Ops','CSV export required'); s=merge_stakeholder_position(s,'Compliance','CSV export disabled')
        self.c.execute('UPDATE cases SET conflict=? WHERE id=?',(json.dumps(s),cid))
        self.action(cid,{'action':'prd'},'product'); status,error=self.action(cid,{'action':'approve_prd','approved':True},'product')
        self.assertEqual(status,409); self.assertIn('conflict',error['error'].lower()); self.assertEqual(len(db.row_dict(self.c.execute('SELECT * FROM cases WHERE id=?',(cid,)).fetchone())['conflict']['positions']),2)

    def test_stakeholder_contradiction_failure_blocks_approval_and_preserves_positions(self):
        cid=self.create_demo('conflict')
        self.action(cid,{'action':'stakeholder','stakeholder':'Ops','position':'Allow exports for supervisors.'},'product')
        with patch('agent.make_provider',side_effect=RuntimeError('offline')):
            status,state=self.action(cid,{'action':'stakeholder','stakeholder':'Risk','position':'Exports must remain disabled for supervisors.'},'product')
        self.assertEqual(status,200);self.assertEqual(state['conflict']['status'],'needs_human_review')
        self.assertTrue(state['conflict']['conflict']);self.assertEqual(len(state['conflict']['positions']),2)
    def test_explicit_reconciliation_preserves_positions_and_unblocks_approval(self):
        cid=self.create_demo('conflict')
        from engine import merge_stakeholder_position
        s=merge_stakeholder_position([], 'Ops','CSV export required'); s=merge_stakeholder_position(s,'Compliance','CSV export disabled')
        self.c.execute('UPDATE cases SET conflict=? WHERE id=?',(json.dumps(s),cid)); self.action(cid,{'action':'prd'},'product')
        status,case=self.action(cid,{'action':'reconcile_conflict','resolution':'Allow redacted CSV exports for approved team leads.'},'product')
        self.assertEqual(status,200); self.assertFalse(case['conflict']['conflict']); self.assertEqual(len(case['conflict']['positions']),2)
        status,case=self.action(cid,{'action':'approve_prd','approved':True},'product')
        self.assertEqual(status,200); self.assertTrue(any(a['kind']=='ticket' for a in case['artifacts']))

    def test_requester_cannot_propose_engineering_patch(self):
        cid=self.create_demo('ambiguous-bug'); status,_=self.action(cid,{'action':'propose_fix'},'requester'); self.assertEqual(status,403)
    def test_requirement_approval_creates_ticket_only_after_approval(self):
        cid=self.create_demo('ambiguous-requirement'); self.action(cid,{'action':'prd'},'product')
        self.assertEqual(self.c.execute("SELECT count(*) FROM artifacts WHERE case_id=? AND kind='ticket'",(cid,)).fetchone()[0],0)
        _,case=self.action(cid,{'action':'approve_prd','approved':True},'product')
        self.assertEqual(len([a for a in case['artifacts'] if a['kind']=='ticket']),1)
    def test_requester_validation_reopens_unsuccessful_delivery(self):
        from app import now
        cid=self.create_demo('ambiguous-bug')
        self.c.execute("UPDATE cases SET status='in_progress' WHERE id=?",(cid,))
        self.c.execute("INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)",(cid,'ticket','Ticket','{}','delivered',now()))
        _,case=self.action(cid,{'action':'change_status','status':'resolved','validated':True,'successful':False},'requester')
        self.assertEqual(case['status'],'investigating'); self.assertTrue(any(e['kind']=='reopened' for e in case['events']))
    def test_request_and_message_validation(self):
        self.assertFalse(validate_description('  bad  ')); self.assertTrue(validate_description('A detailed issue report'))
        self.assertFalse(validate_message('x')); self.assertTrue(validate_message('Please check this report'))

if __name__=='__main__':unittest.main()
