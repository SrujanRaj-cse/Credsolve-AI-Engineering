from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
from pathlib import Path
import json, logging, mimetypes, os, re, time, uuid, traceback
from db import connect, init_db, row_dict
from engine import classify_request, next_question, resolution_after_tests, merge_stakeholder_position, reconcile_stakeholder_conflict, make_prd
from llm import assess, ask

ROOT=Path(__file__).parent
logging.basicConfig(level=os.environ.get('LOG_LEVEL','INFO'), format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('resolvedesk')
MAX_BODY=12000
SCENARIOS={
 'ambiguous-bug':('Collection dashboard numbers do not reconcile','The collection dashboard is showing incorrect numbers.'),
 'ambiguous-requirement':('Improve agent productivity with AI','We need AI to improve agent productivity.'),
 'after-hours':('Agents blocked from calling after 7 PM','The system is not allowing agents to call customers after 7 PM. Please fix this.'),
 'conflict':('Conflicting export requirements','We need an option to download reports.'),
 'failed-fix':('Reconciliation defect with failed test','Collection totals are lower than the settled ledger total; expected 104, dashboard shows 99.'),
}

def now(): return time.time()
def validate_description(text): return isinstance(text,str) and 8<=len(text.strip())<=2000
def validate_message(text): return isinstance(text,str) and 2<=len(text.strip())<=1200
def event(c, cid, kind, title, detail, actor='agent'):
    c.execute('INSERT INTO events(case_id,kind,title,detail,actor,created) VALUES(?,?,?,?,?,?)',(cid,kind,title,detail[:3000],actor,now()))
def get_case(c,cid): return row_dict(c.execute('SELECT * FROM cases WHERE id=?',(cid,)).fetchone())
def all_context(c,cid): return [r['body'] for r in c.execute("SELECT body FROM messages WHERE case_id=? ORDER BY id",(cid,)).fetchall()]
def full_case(c,cid):
    case=get_case(c,cid)
    if not case:return None
    case['messages']=[dict(r) for r in c.execute('SELECT id,role,author,body,created FROM messages WHERE case_id=? ORDER BY id',(cid,))]
    case['events']=[dict(r) for r in c.execute('SELECT id,kind,title,detail,actor,created FROM events WHERE case_id=? ORDER BY id DESC LIMIT 40',(cid,))]
    case['artifacts']=[dict(r) for r in c.execute('SELECT id,kind,title,payload,status,created FROM artifacts WHERE case_id=? ORDER BY id DESC',(cid,))]
    for a in case['artifacts']:
        try:a['payload']=json.loads(a['payload'])
        except:pass
    return case

def knowledge(c,text):
    rows=c.execute('SELECT * FROM knowledge ORDER BY confidence DESC LIMIT 30').fetchall()
    terms=set(re.findall(r'[a-z0-9]+',text.lower()))
    ranked=[]
    for r in rows:
        words=set(re.findall(r'[a-z0-9]+',(r['title']+' '+r['body']).lower()))
        score=len(terms & words)/max(len(terms),1)
        if score>0.05: ranked.append((score,dict(r)))
    return [item[1] for item in sorted(ranked, key=lambda item: (-item[0], item[1]['id']))[:4]]

class Handler(BaseHTTPRequestHandler):
    server_version='ResolveDesk/1.0'
    def log_message(self,fmt,*args): log.info('%s %s',self.client_address[0],fmt%args)
    def respond(self,status,data,headers=None):
        raw=json.dumps(data,ensure_ascii=False).encode() if not isinstance(data,bytes) else data
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store')
        if headers:
            for k,v in headers.items():self.send_header(k,v)
        self.end_headers(); self.wfile.write(raw)
    def body(self):
        n=int(self.headers.get('Content-Length','0'))
        if n>MAX_BODY: raise ValueError('Request body exceeds 12 KB')
        data=json.loads(self.rfile.read(n) or b'{}')
        if not isinstance(data,dict): raise ValueError('JSON body must be an object')
        return data
    def role(self): return self.headers.get('X-Role','requester').lower()
    def require(self,allowed):
        if self.role() not in allowed: self.respond(403,{'error':'Role is not authorized for this action'}); return False
        return True
    def do_GET(self):
        path=urlparse(self.path).path
        if path.startswith('/api/'):
            with connect() as c:
                if path=='/api/health': return self.respond(200,{'ok':True,'service':'ResolveDesk','provider':'groq' if os.getenv('GROQ_API_KEY') else 'local fallback'})
                if path=='/api/dashboard':
                    cases=[row_dict(r) for r in c.execute('SELECT * FROM cases ORDER BY updated DESC').fetchall()]
                    counts={s:c.execute('SELECT count(*) n FROM cases WHERE status=?',(s,)).fetchone()['n'] for s in ['clarifying','investigating','awaiting_approval','in_progress','escalated','resolved']}
                    return self.respond(200,{'cases':cases,'counts':counts,'knowledge':c.execute('SELECT count(*) n FROM knowledge').fetchone()['n'],'provider':'groq' if os.getenv('GROQ_API_KEY') else 'local fallback'})
                m=re.fullmatch(r'/api/cases/([\w-]+)',path)
                if m:
                    data=full_case(c,m.group(1)); return self.respond(200,data) if data else self.respond(404,{'error':'Case not found'})
                if path=='/api/knowledge': return self.respond(200,{'items':[dict(r) for r in c.execute('SELECT * FROM knowledge ORDER BY created DESC').fetchall()]})
                if path=='/api/evaluation':
                    from evaluation import run_evaluation
                    return self.respond(200,run_evaluation())
            return self.respond(404,{'error':'API route not found'})
        rel='index.html' if path=='/' else unquote(path.lstrip('/'))
        file=(ROOT/'static'/rel).resolve()
        if not str(file).startswith(str((ROOT/'static').resolve())) or not file.is_file(): return self.respond(404,{'error':'Not found'})
        raw=file.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(file)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(raw))); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(raw)
    def do_POST(self):
        path=urlparse(self.path).path
        try: data=self.body()
        except (ValueError,json.JSONDecodeError) as e:return self.respond(400,{'error':str(e)})
        try:
            with connect() as c:
                if path=='/api/cases':
                    text=str(data.get('description','')).strip()
                    if not validate_description(text):return self.respond(400,{'error':'Describe the issue in 8–2,000 characters.'})
                    title=str(data.get('title') or text[:72]).strip()[:120]
                    case_id=uuid.uuid4().hex[:10]
                    prior=[]
                    dup=c.execute('SELECT id,title,description,kind,status FROM cases ORDER BY updated DESC LIMIT 50').fetchall()
                    for row in dup:
                        if set(re.findall(r'\w+',text.lower())) & set(re.findall(r'\w+',row['description'].lower())):prior.append(row['description'])
                    result,question,meta=ask(text,prior)
                    guarded=classify_request(text,prior)
                    if guarded['kind'] in {'bug','configuration'}:
                        result.update({k:guarded[k] for k in ('kind','confidence','rationale','sufficient_context','needs_human_review','signals')})
                    status='clarifying' if not result['sufficient_context'] else ('investigating' if result['kind']=='bug' else 'clarifying')
                    c.execute('INSERT INTO cases(id,title,description,kind,status,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(case_id,title,text,result['kind'],status,result['confidence'],result['rationale'],int(result['sufficient_context']),now(),now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'requester','You',text,now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'agent','ResolveDesk',question,now()))
                    event(c,case_id,'classification','Request classified',json.dumps({'kind':result['kind'],'confidence':result['confidence'],'rationale':result['rationale'],'provider':meta,'similar_cases':[r['id'] for r in dup[:3]]}))
                    for item in knowledge(c,text): event(c,case_id,'knowledge','Relevant memory retrieved',json.dumps({'source':item['source'],'title':item['title'],'body':item['body']}))
                    event(c,case_id,'question','Context requested',question)
                    return self.respond(201,full_case(c,case_id))
                m=re.fullmatch(r'/api/demo/([\w-]+)',path)
                if m:
                    slug=m.group(1)
                    if slug not in SCENARIOS:return self.respond(404,{'error':'Unknown demo scenario'})
                    title,text=SCENARIOS[slug]
                    result,question,meta=ask(text,[])
                    guarded=classify_request(text,[])
                    if guarded['kind'] in {'bug','configuration'}:
                        result.update({k:guarded[k] for k in ('kind','confidence','rationale','sufficient_context','needs_human_review','signals')})
                    if slug=='failed-fix':
                        result.update(kind='bug',confidence=.82,rationale='A current collection total mismatch is unexpected behavior; reproduce it against the ledger and retain failing evidence.')
                    case_id=uuid.uuid4().hex[:10]
                    status='investigating' if result['kind']=='bug' else 'clarifying'
                    c.execute('INSERT INTO cases(id,title,description,kind,status,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(case_id,title,text,result['kind'],status,result['confidence'],result['rationale'],int(result['sufficient_context']),now(),now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'requester','Demo stakeholder',text,now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'agent','ResolveDesk',question,now()))
                    event(c,case_id,'classification','Initial classification',json.dumps({'kind':result['kind'],'confidence':result['confidence'],'rationale':result['rationale'],'provider':meta}))
                    event(c,case_id,'question','Context requested',question)
                    if slug=='conflict':
                        state=merge_stakeholder_position([], 'Operations', 'Reports must be downloadable as CSV by all team leads.')
                        state=merge_stakeholder_position(state, 'Compliance', 'Exports must be disabled for customer-level data.')
                        c.execute('UPDATE cases SET conflict=? WHERE id=?',(json.dumps(state),case_id))
                        event(c,case_id,'conflict','Stakeholder conflict detected',json.dumps(state))
                        event(c,case_id,'question','Approval paused','Two positions conflict. The case remains open until scope or policy is reconciled.')
                    if slug=='failed-fix':
                        event(c,case_id,'sandbox','Reproduction evidence','Sandbox ledger: 104 settled items. Dashboard aggregate: 99. Five reversals were excluded by a UTC/local-day boundary mismatch. Synthetic evidence only.')
                        event(c,case_id,'test','Evaluation setup','Use “Run tests (simulate failure)” to demonstrate recovery and evidence-preserving escalation.')
                    return self.respond(201,full_case(c,case_id))
                if path.endswith('/messages'):
                    m=re.fullmatch(r'/api/cases/([\w-]+)/messages',path)
                    if not m:return self.respond(404,{'error':'Route not found'})
                    cid=m.group(1); case=get_case(c,cid)
                    if not case:return self.respond(404,{'error':'Case not found'})
                    text=str(data.get('message','')).strip()
                    if not validate_message(text):return self.respond(400,{'error':'Message must be 2–1,200 characters.'})
                    author=str(data.get('author') or 'You')[:80]
                    # Agent prompts are not requester answers. Keep role-tagged history
                    # so acknowledgements cannot become evidence or duplicate reports.
                    actor_role='agent' if self.role() in {'product','engineer','admin'} else 'requester'
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,actor_role,author,text,now()))
                    context=all_context(c,cid)
                    requester_answers=[r['body'] for r in c.execute("SELECT body FROM messages WHERE case_id=? AND role='requester' ORDER BY id",(cid,)).fetchall()][1:]
                    if actor_role=='requester' and text.lower().strip(' .!?') in {'yes','yep','yeah','correct','right'}:
                        new={'kind':case['kind'],'confidence':case['confidence'],'rationale':case['rationale'],'sufficient_context':bool(case['sufficient']),'needs_human_review':case['confidence']<.65}
                    else:
                        # LLM follow-up receives the complete case transcript; deterministic
                        # guardrails remain authoritative for high-signal bug reports.
                        new,meta=assess(case['description']+'\nLatest message: '+text,context)
                        guarded=classify_request(case['description']+' '+text,requester_answers)
                        if guarded['kind']=='bug' or (case['kind']=='configuration' and guarded['kind']=='bug'):
                            new.update({k:guarded[k] for k in ('kind','confidence','rationale','sufficient_context','needs_human_review','signals')})
                    if new['kind']!=case['kind']:
                        event(c,cid,'reclassification','Classification revisited',json.dumps({'from':case['kind'],'to':new['kind'],'reason':new['rationale']}))
                    q=new.get('question') or next_question(case['description']+' '+text,requester_answers)['text']
                    c.execute('UPDATE cases SET kind=?,confidence=?,rationale=?,sufficient=?,status=?,updated=? WHERE id=?',(new['kind'],new['confidence'],new['rationale'],int(new['sufficient_context']),'investigating' if new['kind']=='bug' else 'clarifying',now(),cid))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,'agent','ResolveDesk',q,now()))
                    event(c,cid,'question','Follow-up',q)
                    return self.respond(200,full_case(c,cid))
                m=re.fullmatch(r'/api/cases/([\w-]+)/action',path)
                if m:return self.action(c,m.group(1),data)
            return self.respond(404,{'error':'API route not found'})
        except Exception as e:
            log.exception('Request failed: %s %s',self.command,path)
            return self.respond(500,{'error':'The request could not be completed. Details were logged.', 'detail':str(e)[:220]})
    def action(self,c,cid,data):
        case=get_case(c,cid)
        if not case:return self.respond(404,{'error':'Case not found'})
        action=data.get('action'); actor=self.role()
        if action in ('approve_fix','approve_prd','create_ticket','stakeholder') and not self.require({'product','engineer','admin'}):return
        if action=='change_status' and data.get('status')!='resolved' and not self.require({'product','engineer','admin'}):return
        if action=='investigate':
            evidence=knowledge(c,case['description'])
            entries=[]
            if case['kind']=='configuration' and '7 PM' in case['description']:
                entries=[{'tool':'policy_lookup','result':'Default outbound window: 08:00–19:00 local customer time; segment overrides require compliance approval.','source':'Compliance policy sample'}, {'tool':'dialer_config','result':'Configuration value is unverified in the live tenant; sandbox has no production connection.','source':'Synthetic adapter'}]
            elif 'collection' in case['description'].lower() or case['kind']=='bug':
                entries=[{'tool':'ledger_query','result':'Synthetic ledger and dashboard aggregates can be compared by settled_at date.','source':'Sandbox database'}, {'tool':'log_search','result':'No live logs connected. Sandbox reproduction indicates UTC/local-day boundary and reversal-filter hypotheses.','source':'Synthetic logs'}, {'tool':'api_probe','result':'Read-only API probe simulated; no production endpoint configured.','source':'Sandbox API'}]
            else: entries=[{'tool':'capability_search','result':'No matching capability documented; discovery needed before solution selection.','source':'Product knowledge base'}]
            payload={'observations':entries,'knowledge':evidence,'safety':'Sandbox and curated knowledge only. No production systems were accessed.'}
            event(c,cid,'investigation','Investigation completed',json.dumps(payload))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('investigating',now(),cid))
        elif action=='propose_fix':
            if case['kind']!='bug':return self.respond(409,{'error':'A proposed code fix requires a bug classification.'})
            if not self.require({'engineer','admin'}):return
            payload={'hypothesis':'Normalize settled_at to the policy timezone before grouping; preserve reversal filtering.', 'files':['sandbox/collection_aggregate.py'], 'diff':'- group_by(settled_at.date())\n+ group_by(to_policy_timezone(settled_at).date())', 'tests':['test_daily_collection_boundary','test_reversed_payments_excluded'], 'production_change':False}
            cur=c.execute('INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)',(cid,'patch','Sandbox patch proposal',json.dumps(payload),'pending approval',now()))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('awaiting_approval',now(),cid))
            event(c,cid,'proposal','Fix proposed for review',json.dumps(payload))
        elif action=='run_tests':
            if not self.require({'engineer','admin'}):return
            passed=bool(data.get('pass',True)); output='2 tests passed: UTC boundary and reversal filtering.' if passed else str(data.get('output') or 'Expected 104; got 99. UTC boundary test failed.')
            result=resolution_after_tests(passed,output)
            event(c,cid,'test','Sandbox validation '+('passed' if passed else 'failed'),json.dumps({'result':result,'output':output}))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',(result['status'],now(),cid))
            if not passed: event(c,cid,'escalation','Escalated with evidence',result['summary'],'agent')
            else:
                c.execute('INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)',(cid,'validation','Sandbox test run',json.dumps({'output':output,'production_change':False}),'passed; review required',now()))
        elif action=='approve_fix':
            rows=c.execute("SELECT * FROM artifacts WHERE case_id=? AND kind='patch' ORDER BY id DESC LIMIT 1",(cid,)).fetchone()
            if not rows:return self.respond(409,{'error':'No patch proposal is awaiting review.'})
            if data.get('approved') is not True:return self.respond(400,{'error':'Set approved=true to approve the sandbox change.'})
            c.execute("UPDATE artifacts SET status='approved for sandbox' WHERE id=?",(rows['id'],))
            c.execute('INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)',(cid,'pull_request','Review packet (local sandbox)',rows['payload'],'draft',now()))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('in_progress',now(),cid))
            event(c,cid,'approval','Human approved sandbox proposal',f'Approved by {actor}. A local review packet was created; production deployment is not available.')
        elif action=='prd':
            payload=make_prd(case['title'],case['description'],all_context(c,cid))
            c.execute('UPDATE cases SET prd=?,status=?,updated=? WHERE id=?',(json.dumps(payload),'awaiting_approval',now(),cid))
            event(c,cid,'prd','Implementation-ready PRD draft generated',json.dumps(payload))
        elif action=='stakeholder':
            state=merge_stakeholder_position(case.get('conflict') or [],str(data.get('stakeholder','Stakeholder')),str(data.get('position','')))
            if len(str(data.get('position','')).strip())<2:return self.respond(400,{'error':'Add a position of at least 2 characters.'})
            c.execute('UPDATE cases SET conflict=?,updated=? WHERE id=?',(json.dumps(state),now(),cid))
            event(c,cid,'stakeholder','Stakeholder position recorded',json.dumps(state),actor)
            if state['conflict']:event(c,cid,'conflict','Conflict remains open','Approval is paused; both positions remain visible.')
        elif action=='reconcile_conflict':
            if not self.require({'product','admin'}):return
            try: state=reconcile_stakeholder_conflict(case.get('conflict') or {},str(data.get('resolution','')),actor)
            except ValueError as e:return self.respond(400,{'error':str(e)})
            c.execute('UPDATE cases SET conflict=?,updated=? WHERE id=?',(json.dumps(state),now(),cid))
            event(c,cid,'reconciliation','Stakeholder conflict reconciled',json.dumps(state),actor)
        elif action=='approve_prd':
            case=get_case(c,cid)
            if not case['prd']:return self.respond(409,{'error':'Generate a PRD before review.'})
            if case.get('conflict') and case['conflict'].get('conflict'):return self.respond(409,{'error':'Resolve stakeholder conflict before approving the PRD.'})
            if data.get('approved') is not True:return self.respond(400,{'error':'Set approved=true to approve this PRD.'})
            if c.execute("SELECT 1 FROM artifacts WHERE case_id=? AND kind='ticket' LIMIT 1",(cid,)).fetchone():
                return self.respond(409,{'error':'This approved PRD already has an engineering ticket.'})
            event(c,cid,'approval','Stakeholder approved PRD',f'Approved by {actor}; decision preserved in the case history.')
            c.execute('INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)',(cid,'ticket','Engineering ticket',json.dumps(case['prd']),'open',now()))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('in_progress',now(),cid))
        elif action=='create_ticket':
            return self.respond(409,{'error':'Tickets are created only after stakeholder PRD approval.'})
        elif action=='change_status':
            status=str(data.get('status',''))
            if status not in ('clarifying','investigating','awaiting_approval','in_progress','escalated','resolved'):return self.respond(400,{'error':'Invalid status.'})
            if status=='resolved' and not data.get('validated'):return self.respond(409,{'error':'Requester validation is required before resolving.'})
            event(c,cid,'status','Case status updated',f'{case["status"]} → {status}. '+str(data.get('note',''))[:500],actor)
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',(status,now(),cid))
            if status=='resolved' and data.get('successful') is False:
                c.execute('UPDATE cases SET status=? WHERE id=?',('investigating',cid)); event(c,cid,'reopened','Resolution did not address the issue','Requester feedback reopened the case.',actor)
        else:return self.respond(400,{'error':'Unknown action'})
        return self.respond(200,full_case(c,cid))

if __name__=='__main__':
    init_db()
    host=os.environ.get('HOST','127.0.0.1'); port=int(os.environ.get('PORT','8000'))
    log.info('ResolveDesk listening at http://%s:%d',host,port)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
