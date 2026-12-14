"""Red-first regression coverage for the requested Phase 1 bugs."""
import io
import hashlib
import json
import secrets
import tempfile
import unittest
from pathlib import Path

import db
from app import Handler, SCENARIOS, now
from engine import classify_request, merge_stakeholder_position, next_question


class DirectHandler(Handler):
    def __init__(self, path, payload, role='requester', user='alice', on_respond=None):
        self.path = path
        self.command = 'POST'
        self.client_address = ('test', 0)
        body = json.dumps(payload).encode()
        self.rfile = io.BytesIO(body)
        token=secrets.token_urlsafe(24); digest=hashlib.sha256(token.encode()).hexdigest()
        with db.connect() as connection:
            connection.execute('INSERT OR REPLACE INTO users(username,display_name,role,password_hash,active,created) VALUES(?,?,?,?,1,?)',(user,user,role,'test-only',now()))
            connection.execute('INSERT INTO sessions(token_hash,username,expires,created) VALUES(?,?,?,?)',(digest,user,now()+3600,now()))
        self.headers = {'Content-Length': str(len(body)), 'X-Role': 'admin', 'X-User-ID': 'forged', 'Cookie':f'resolvedesk_session={token}'}
        self.on_respond = on_respond
        self.result = None
        self.wfile = self.Capture(self)

    class Capture:
        def __init__(self, handler): self.handler = handler
        def write(self, raw):
            data = json.loads(raw)
            self.handler.result = (self.handler.response_status, data)
            if self.handler.on_respond:
                self.handler.on_respond(self.handler.response_status, data)

    def send_response(self, status, message=None): self.response_status = status
    def send_header(self, *args): pass
    def end_headers(self): pass


class PhaseOneRegressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self.temp.name) / 'phase1.sqlite3'
        db.init_db()
        self.connection = db.connect()
        self.addCleanup(self.connection.close)
        self.addCleanup(self.temp.cleanup)

    def create_case(self, description='The collection dashboard is wrong.', owner='alice'):
        case_id = 'phase1case'
        result = classify_request(description)
        self.connection.execute(
            'INSERT INTO cases(id,title,description,kind,status,requester,owner_id,confidence,rationale,sufficient,created,updated) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
            (case_id, 'Test case', description, result['kind'], 'investigating', owner, owner,
             result['confidence'], result['rationale'], 0, now(), now()),
        )
        self.connection.commit()
        return case_id

    def post(self, path, payload, role='requester', user='alice', on_respond=None):
        handler = DirectHandler(path, payload, role, user, on_respond)
        handler.do_POST()
        return handler.result

    def get(self,path,role='requester',user='alice'):
        handler=DirectHandler.__new__(DirectHandler);handler.path=path;handler.command='GET';handler.headers={}
        handler.client_address=('test',0);handler.result=None;handler.on_respond=None;handler.wfile=DirectHandler.Capture(handler)
        token=secrets.token_urlsafe(24);digest=hashlib.sha256(token.encode()).hexdigest()
        with db.connect() as connection:
            connection.execute('INSERT OR REPLACE INTO users(username,display_name,role,password_hash,active,created) VALUES(?,?,?,?,1,?)',(user,user,role,'test-only',now()))
            connection.execute('INSERT INTO sessions(token_hash,username,expires,created) VALUES(?,?,?,?)',(digest,user,now()+3600,now()))
        handler.headers={'Cookie':f'resolvedesk_session={token}'}
        handler.do_GET();return handler.result

    def test_requesters_only_list_read_and_post_to_owned_cases(self):
        case_id=self.create_case(owner='alice')
        self.connection.execute('INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',('othercase','Other','Different user case','bug','investigating','bob',.7,'Evidence',now(),now()))
        self.connection.commit()
        status,dashboard=self.get('/api/dashboard',user='alice')
        self.assertEqual(status,200);self.assertEqual({item['id'] for item in dashboard['cases']},{case_id})
        self.assertEqual(self.get('/api/cases/othercase',user='alice')[0],404)
        self.assertEqual(self.post(f'/api/cases/othercase/messages',{'message':'Please investigate this issue.'},user='alice')[0],404)
        self.assertEqual(self.get(f'/api/cases/{case_id}',user='alice')[0],200)

    def test_intake_is_committed_before_response(self):
        visible_at_response = []
        def observe(status, body):
            if status == 201:
                with db.connect() as other:
                    visible_at_response.append(other.execute('SELECT 1 FROM cases WHERE id=?', (body['id'],)).fetchone() is not None)
        status, body = self.post('/api/cases', {'description': 'The dashboard shows incorrect amounts.'}, on_respond=observe)
        self.assertEqual(status, 201)
        self.assertEqual(visible_at_response, [True], 'the case must be committed before the server responds')

    def test_privileged_reply_keeps_the_human_role(self):
        case_id = self.create_case()
        status, body = self.post(f'/api/cases/{case_id}/messages', {'message': 'Our approved policy permits this.'}, role='product')
        self.assertEqual(status, 200)
        self.assertEqual(body['messages'][-2]['role'], 'product')

    def test_trusted_role_headers_cannot_escalate_server_session(self):
        case_id=self.create_case()
        status,_=self.post(f'/api/cases/{case_id}/action',{'action':'approve_prd','approved':True},role='requester')
        self.assertEqual(status,403)

    def test_workspace_api_rejects_requests_without_a_session(self):
        handler=DirectHandler('/api/cases',{'description':'The collection dashboard shows incorrect amounts.'})
        handler.headers.pop('Cookie')
        handler.do_POST()
        self.assertEqual(handler.result[0],401)

    def test_requester_cannot_resolve_before_a_delivered_artifact(self):
        case_id = self.create_case()
        status, body = self.post(f'/api/cases/{case_id}/action',
                                 {'action': 'change_status', 'status': 'resolved', 'validated': True}, user='alice')
        self.assertEqual(status, 409)
        self.assertNotEqual(body.get('status'), 'resolved')

    def test_requester_cannot_resolve_another_owners_case(self):
        case_id = self.create_case(owner='alice')
        self.connection.execute("UPDATE cases SET status='in_progress' WHERE id=?", (case_id,))
        self.connection.execute("INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)",
                                (case_id, 'ticket', 'Ticket', '{}', 'delivered', now()))
        self.connection.commit()
        status, _ = self.post(f'/api/cases/{case_id}/action',
                              {'action': 'change_status', 'status': 'resolved', 'validated': True}, user='bob')
        self.assertEqual(status, 404)

    def test_case_owner_can_validate_after_delivery_is_recorded(self):
        case_id = self.create_case(owner='alice')
        self.connection.execute("UPDATE cases SET status='in_progress' WHERE id=?", (case_id,))
        self.connection.execute("INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)",
                                (case_id, 'ticket', 'Ticket', '{}', 'delivered', now()))
        self.connection.commit()
        status, body = self.post(f'/api/cases/{case_id}/action',
                                 {'action': 'change_status', 'status': 'resolved', 'validated': True}, user='alice')
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'resolved')

    def test_after_hours_question_takes_precedence_over_agent_productivity(self):
        text = SCENARIOS['after-hours'][1]
        question = next_question(text, [])['text'].lower()
        self.assertIn('policy', question)
        self.assertNotIn('productivity', question)

    def test_policy_evidence_survives_later_follow_up_messages(self):
        description = 'The system is not allowing agents to call customers after 7 PM.'
        first = 'Approved policy permits this segment until 9 PM.'
        later = 'It affects all agents on the East dialer.'
        case_id = self.create_case(description)
        self.connection.execute("UPDATE cases SET kind='configuration' WHERE id=?", (case_id,))
        self.connection.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',
                                 (case_id, 'requester', 'alice', description, now()))
        self.connection.commit()
        self.assertEqual(self.post(f'/api/cases/{case_id}/messages', {'message': first})[1]['kind'], 'configuration')
        final = self.post(f'/api/cases/{case_id}/messages', {'message': later})[1]
        self.assertEqual(final['kind'], 'configuration')

    def test_common_failure_reports_classify_as_bugs(self):
        for text in ('WhatsApp messages not received', 'exports are failing', 'payments are lower than the ledger'):
            with self.subTest(text=text):
                self.assertEqual(classify_request(text)['kind'], 'bug')

    def test_paraphrased_equivalent_stakeholder_positions_are_not_a_conflict(self):
        state = merge_stakeholder_position([], 'Operations', 'Team leads need CSV exports.')
        state = merge_stakeholder_position(state, 'Finance', 'CSV downloads should be available to team leads.')
        self.assertFalse(state['conflict'])
        self.assertEqual(len(state['positions']), 2)

    def test_differently_worded_opposite_positions_are_a_conflict(self):
        state = merge_stakeholder_position([], 'Operations', 'Team leads need CSV exports.')
        state = merge_stakeholder_position(state, 'Compliance', 'Customer reports must remain online only; exports are prohibited.')
        self.assertTrue(state['conflict'])
        self.assertEqual(len(state['positions']), 2)


if __name__ == '__main__':
    unittest.main()
