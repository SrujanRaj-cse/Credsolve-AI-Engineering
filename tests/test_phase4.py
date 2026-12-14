import json, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import db
from app import Handler, now, full_case, knowledge
from scheduler import tick

class FakeHandler:
    def __init__(self, role='product'): self.actor=role; self.result=None
    def role(self): return self.actor
    def user_id(self): return 'owner'
    def require(self,allowed):
        if self.actor not in allowed:self.respond(403,{'error':'Role is not authorized'});return False
        return True
    def respond(self,status,data,headers=None):self.result=(status,data);return self.result

class Phase4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db.DB_PATH=Path(self.tmp.name)/'db.sqlite';db.init_db();self.c=db.connect();self.addCleanup(self.c.close);self.addCleanup(self.tmp.cleanup)
        self.cid='phase4case'; t=now()
        self.c.execute("INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(self.cid,'Exports failing','Exports are failing for all operators','bug','clarifying','owner',.8,'Observed failure',0,t,t))
    def action(self,body,role='product'):
        h=FakeHandler(role);Handler.action(h,self.c,self.cid,body);return h.result
    def test_prd_versions_are_complete_immutable_and_preserve_decisions(self):
        from engine import merge_stakeholder_position
        conflict=merge_stakeholder_position([], 'Ops','CSV export is required');conflict=merge_stakeholder_position(conflict,'Risk','CSV export is prohibited')
        self.c.execute('UPDATE cases SET conflict=? WHERE id=?',(json.dumps(conflict),self.cid))
        self.action({'action':'prd'});first=full_case(self.c,self.cid)['prd'];self.assertTrue({'problem','users','impact','existing_capabilities','alternatives','edge_cases','open_questions','acceptance_criteria','measurable_metrics'}<=set(first))
        self.action({'action':'reconcile_conflict','resolution':'Use CSV only for approved support groups.'})
        self.action({'action':'prd'});case=full_case(self.c,self.cid)
        self.assertEqual([v['version'] for v in reversed(case['prd_versions'])],[1,2,3])
        self.assertTrue(any('approved support groups' in d for d in case['prd']['decisions']))
    def test_ticket_requires_approval_is_idempotent_and_updates_structured_fields(self):
        self.action({'action':'prd'});self.assertEqual(self.c.execute('SELECT count(*) FROM tickets').fetchone()[0],0)
        self.action({'action':'approve_prd','approved':True});self.action({'action':'approve_prd','approved':True})
        case=full_case(self.c,self.cid);self.assertEqual(len(case['tickets']),1)
        tid=case['tickets'][0]['id'];status,_=self.action({'action':'update_ticket','ticket_id':tid,'owner':'Asha','status':'in_progress','blockers':'API contract, access','due_date':'2027-01-01'})
        self.assertEqual(status,200);t=full_case(self.c,self.cid)['tickets'][0];self.assertEqual(t['owner'],'Asha');self.assertEqual(t['blockers'],['API contract','access'])
    def test_ticket_validation_rejects_malformed_due_date(self):
        self.action({'action':'prd'});self.action({'action':'approve_prd','approved':True});tid=full_case(self.c,self.cid)['tickets'][0]['id']
        status,_=self.action({'action':'update_ticket','ticket_id':tid,'owner':'Asha','status':'open','due_date':'tomorrow','blockers':[]});self.assertEqual(status,400)
    def test_scheduler_followups_are_persisted_and_idempotent(self):
        old=now()-3*86400;self.c.execute("UPDATE cases SET status='awaiting_approval',updated=? WHERE id=?",(old,self.cid))
        self.assertEqual(tick(self.c,now()),1);self.assertEqual(tick(self.c,now()+30),0)
        self.assertEqual(self.c.execute("SELECT count(*) FROM messages WHERE author='ResolveDesk scheduler'").fetchone()[0],1)
    def test_scheduler_marks_overdue_ticket_and_requests_validation_after_delivery(self):
        self.action({'action':'prd'});self.action({'action':'approve_prd','approved':True});ticket=full_case(self.c,self.cid)['tickets'][0]
        yesterday=(datetime.now(timezone.utc).date()-timedelta(days=1)).isoformat();self.c.execute('UPDATE tickets SET due_date=? WHERE id=?',(yesterday,ticket['id']))
        at=now()+86401;self.c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('in_progress',at-86401,self.cid));self.c.execute("INSERT INTO events(case_id,kind,title,detail,actor,created) VALUES(?,?,?,?,?,?)",(self.cid,'delivery','delivered','ok','engineer',at-86401))
        tick(self.c,at);t=full_case(self.c,self.cid)['tickets'][0];self.assertEqual(t['status'],'blocked');self.assertTrue(any('Past due' in b for b in t['blockers']))
        self.assertTrue(self.c.execute("SELECT 1 FROM events WHERE case_id=? AND title='Requester validation reminder'",(self.cid,)).fetchone())
    def test_human_correction_and_owner_validation_write_attributed_knowledge(self):
        status,_=self.action({'action':'correct_answer','correction':'Verified: exported totals exclude reversed payments.'},'requester');self.assertEqual(status,200)
        memories=knowledge(self.c,'What do collection totals exclude when payments are reversed?');self.assertTrue(any(row['kind']=='human_correction' for row in memories))
        self.c.execute("UPDATE cases SET status='in_progress' WHERE id=?",(self.cid,));self.c.execute("INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)",(self.cid,'patch','Fix','{}','delivered',now()))
        status,_=self.action({'action':'change_status','status':'resolved','validated':True,'successful':True,'note':'Requester verified the export now matches'},'requester');self.assertEqual(status,200)
        kinds={r['kind'] for r in self.c.execute('SELECT kind FROM knowledge WHERE case_id=?',(self.cid,))};self.assertTrue({'human_correction','resolved_case'}<=kinds)

if __name__=='__main__':unittest.main()
