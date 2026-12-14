from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
from pathlib import Path
import json, logging, mimetypes, os, re, time, uuid, traceback
from http.cookies import SimpleCookie
from datetime import datetime, timedelta, timezone
from env_config import load_local_env
load_local_env()
from db import connect, init_db, row_dict
from engine import classify_request, next_question, resolution_after_tests, merge_stakeholder_position, reconcile_stakeholder_conflict, make_prd
from agent import run_agent, run_sandbox_resolution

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
def record_telemetry(c,cid,result):
    provider=result.get('provider','unknown'); model=result.get('model') or os.getenv('LLM_MODEL','openai/gpt-oss-120b')
    input_rate=os.getenv('LLM_INPUT_COST_PER_1M'); output_rate=os.getenv('LLM_OUTPUT_COST_PER_1M')
    for call in result.get('model_calls',[]) or [{'latency_ms':result.get('latency_ms',0),'error':result.get('degraded_reason')}]:
        it=call.get('input_tokens'); ot=call.get('output_tokens')
        try:cost=(int(it)*float(input_rate)+int(ot)*float(output_rate))/1_000_000 if it is not None and ot is not None and input_rate and output_rate else None
        except (ValueError,TypeError):cost=None
        c.execute('INSERT INTO telemetry(case_id,kind,name,provider,model,latency_ms,input_tokens,output_tokens,cost_usd,error,detail,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(cid,'model',model,provider,model,call.get('latency_ms'),it,ot,cost,call.get('error') or result.get('degraded_reason'),json.dumps({'cost_status':'estimated' if cost is not None else 'unavailable; configure price rates'}),now()))
    for call in result.get('tool_trace',[]):
        c.execute('INSERT INTO telemetry(case_id,kind,name,provider,model,latency_ms,error,detail,created) VALUES(?,?,?,?,?,?,?,?,?)',(cid,'tool',str(call.get('name','tool')),'local',None,call.get('latency_ms'),call.get('error'),json.dumps({'result_ok':call.get('result',{}).get('ok') if isinstance(call.get('result'),dict) else None}),now()))
def get_case(c,cid): return row_dict(c.execute('SELECT * FROM cases WHERE id=?',(cid,)).fetchone())
def all_context(c,cid): return [r['body'] for r in c.execute("SELECT body FROM messages WHERE case_id=? ORDER BY id",(cid,)).fetchall()]
def full_case(c,cid):
    case=get_case(c,cid)
    if not case:return None
    case['messages']=[dict(r) for r in c.execute('SELECT id,role,author,body,created FROM messages WHERE case_id=? ORDER BY id',(cid,))]
    case['events']=[dict(r) for r in c.execute('SELECT id,kind,title,detail,actor,created FROM events WHERE case_id=? ORDER BY id DESC LIMIT 40',(cid,))]
    case['artifacts']=[dict(r) for r in c.execute('SELECT id,kind,title,payload,status,created FROM artifacts WHERE case_id=? ORDER BY id DESC',(cid,))]
    case['prd_versions']=[dict(r) for r in c.execute('SELECT version,payload,actor,created FROM prd_versions WHERE case_id=? ORDER BY version DESC',(cid,))]
    case['tickets']=[dict(r) for r in c.execute('SELECT * FROM tickets WHERE case_id=? ORDER BY id DESC',(cid,))]
    case['telemetry']=[dict(r) for r in c.execute('SELECT id,kind,name,provider,model,latency_ms,input_tokens,output_tokens,cost_usd,error,detail,created FROM telemetry WHERE case_id=? ORDER BY id',(cid,))]
    state=case.get('structured_state') or {}
    case['agent_provider']=state.get('agent_provider','degraded') if isinstance(state,dict) else 'degraded'
    case['agent_degraded_reason']=state.get('degraded_reason','') if isinstance(state,dict) else ''
    for a in case['artifacts']:
        try:a['payload']=json.loads(a['payload'])
        except:pass
    for version in case['prd_versions']:
        try:version['payload']=json.loads(version['payload'])
        except:pass
    for ticket in case['tickets']:
        try:ticket['blockers']=json.loads(ticket['blockers'])
        except:ticket['blockers']=[]
    return case

def knowledge(c,text):
    rows=c.execute('SELECT * FROM knowledge ORDER BY confidence DESC LIMIT 30').fetchall()
    terms=set(re.findall(r'[a-z0-9]+',text.lower()))
    ranked=[]
    for r in rows:
        words=set(re.findall(r'[a-z0-9]+',(r['title']+' '+r['body']).lower()))
        score=len(terms & words)/max(len(terms),1)
        if score>0.05: ranked.append((score,dict(r)))
    return [_knowledge_view(item[1]) for item in sorted(ranked, key=lambda item: (-item[0], item[1]['id']))[:4]]

def save_prd_version(c,cid,payload,actor):
    version=(c.execute('SELECT COALESCE(MAX(version),0)+1 n FROM prd_versions WHERE case_id=?',(cid,)).fetchone()['n'])
    payload=dict(payload); payload['version']=version
    c.execute('INSERT INTO prd_versions(case_id,version,payload,actor,created) VALUES(?,?,?,?,?)',(cid,version,json.dumps(payload),actor,now()))
    c.execute('UPDATE cases SET prd=? WHERE id=?',(json.dumps(payload),cid))
    return payload

def _knowledge_view(row,at=None):
    item=dict(row); at=at or now(); verified=item.get('last_verified') or item.get('created')
    item['outdated']=bool(verified and at-float(verified)>180*86400)
    item['conflict']=bool(item.get('conflict'))
    return item

def learn(c,cid,title,body,kind,source,confidence=.9):
    rows=c.execute('SELECT * FROM knowledge WHERE status=?',( 'active',)).fetchall()
    words=set(re.findall(r'[a-z0-9]+',(title+' '+body).lower()))
    changed=[]
    for row in rows:
        other=set(re.findall(r'[a-z0-9]+',(row['title']+' '+row['body']).lower()))
        overlap=len(words & other)/max(1,len(words | other))
        if overlap>=.35 and (('not ' in body.lower()) != ('not ' in row['body'].lower())):
            c.execute("UPDATE knowledge SET conflict=1,status='conflict' WHERE id=?",(row['id'],)); changed.append(row['id'])
    c.execute('INSERT INTO knowledge(title,body,kind,source,confidence,created,version,status,conflict,last_verified,case_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(title[:180],body[:4000],kind,source,confidence,now(),1,'active',int(bool(changed)),now(),cid))
    if changed:
        c.execute('UPDATE knowledge SET conflict=1,status=\'conflict\' WHERE case_id=? AND title=?',(cid,title[:180]))
    return changed

class Handler(BaseHTTPRequestHandler):
    server_version='ResolveDesk/1.0'
    def log_message(self,fmt,*args): log.info('%s %s',self.client_address[0],fmt%args)
    def respond(self,status,data,headers=None):
        # A POST route may call respond while still inside `with connect()`.
        # Commit the write transaction before bytes can reach the client.
        active=getattr(self,'_active_write_conn',None)
        if active is not None and active.in_transaction: active.commit()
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
    def _session_token(self):
        cookie=SimpleCookie(); cookie.load(self.headers.get('Cookie','')); morsel=cookie.get('resolvedesk_session')
        return morsel.value if morsel else None
    def _load_identity(self,c):
        from auth import session_identity
        self._identity=session_identity(c,self._session_token())
        return self._identity
    def role(self): return (getattr(self,'_identity',None) or {}).get('role','anonymous')
    def user_id(self): return (getattr(self,'_identity',None) or {}).get('username','anonymous')
    def require(self,allowed):
        if self.role() not in allowed: self.respond(403,{'error':'Role is not authorized for this action'}); return False
        return True
    def do_GET(self):
        path=urlparse(self.path).path
        if path.startswith('/api/'):
            with connect() as c:
                identity=self._load_identity(c)
                if path=='/api/session':
                    from auth import demo_credentials
                    return self.respond(200,{'authenticated':bool(identity),'user':{k:identity[k] for k in ('username','name','role')} if identity else None,'demo_credentials':demo_credentials() if not identity else []})
                if path=='/api/health': return self.respond(200,{'ok':True,'service':'ResolveDesk','provider':'groq configured' if (os.getenv('LLM_API_KEY') or os.getenv('GROQ_API_KEY')) else 'degraded local fallback','model':os.getenv('LLM_MODEL','openai/gpt-oss-120b')})
                if not identity:return self.respond(401,{'error':'Sign in to access this workspace.'})
                if path=='/api/dashboard':
                    if self.role()=='requester':cases=[row_dict(r) for r in c.execute('SELECT * FROM cases WHERE owner_id=? ORDER BY updated DESC',(self.user_id(),)).fetchall()]
                    else:cases=[row_dict(r) for r in c.execute('SELECT * FROM cases ORDER BY updated DESC').fetchall()]
                    counts={s:c.execute('SELECT count(*) n FROM cases WHERE status=?',(s,)).fetchone()['n'] for s in ['clarifying','investigating','awaiting_approval','in_progress','escalated','resolved']}
                    if self.role()=='requester':counts={s:c.execute('SELECT count(*) n FROM cases WHERE status=? AND owner_id=?',(s,self.user_id())).fetchone()['n'] for s in counts}
                    knowledge_count=c.execute('SELECT count(*) n FROM knowledge').fetchone()['n'] if self.role()!='requester' else c.execute('SELECT count(*) n FROM knowledge WHERE case_id IS NULL OR case_id IN (SELECT id FROM cases WHERE owner_id=?)',(self.user_id(),)).fetchone()['n']
                    return self.respond(200,{'cases':cases,'counts':counts,'knowledge':knowledge_count,'provider':'groq configured' if (os.getenv('LLM_API_KEY') or os.getenv('GROQ_API_KEY')) else 'degraded local fallback'})
                m=re.fullmatch(r'/api/cases/([\w-]+)',path)
                if m:
                    data=full_case(c,m.group(1))
                    if data and self.role()=='requester' and data.get('owner_id')!=self.user_id():data=None
                    return self.respond(200,data) if data else self.respond(404,{'error':'Case not found'})
                if path=='/api/knowledge':
                    rows=c.execute('SELECT * FROM knowledge ORDER BY created DESC').fetchall() if self.role()!='requester' else c.execute('SELECT * FROM knowledge WHERE case_id IS NULL OR case_id IN (SELECT id FROM cases WHERE owner_id=?) ORDER BY created DESC',(self.user_id(),)).fetchall()
                    return self.respond(200,{'items':[_knowledge_view(r) for r in rows]})
                if path=='/api/evaluation':
                    from evaluation import run_evaluation
                    live=urlparse(self.path).query=='live=1'
                    if live and not self.require({'admin'}):return
                    return self.respond(200,run_evaluation(live=live))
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
                self._active_write_conn=c
                if path=='/api/login':
                    from auth import authenticate,SESSION_SECONDS
                    session=authenticate(c,str(data.get('username','')),str(data.get('password','')))
                    if not session:return self.respond(401,{'error':'Username or password is incorrect.'})
                    self._identity={k:session[k] for k in ('username','name','role')}
                    secure='; Secure' if os.getenv('COOKIE_SECURE','0')=='1' else ''
                    return self.respond(200,{'authenticated':True,'user':self._identity},{'Set-Cookie':f"resolvedesk_session={session['token']}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}{secure}"})
                if path=='/api/logout':
                    from auth import revoke
                    revoke(c,self._session_token())
                    return self.respond(200,{'authenticated':False},{'Set-Cookie':'resolvedesk_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'})
                identity=self._load_identity(c)
                if not identity:return self.respond(401,{'error':'Sign in to access this workspace.'})
                if path=='/api/cases':
                    text=str(data.get('description','')).strip()
                    if not validate_description(text):return self.respond(400,{'error':'Describe the issue in 8–2,000 characters.'})
                    title=str(data.get('title') or text[:72]).strip()[:120]
                    case_id=uuid.uuid4().hex[:10]
                    prior=[]
                    dup=c.execute('SELECT id,title,description,kind,status FROM cases ORDER BY updated DESC LIMIT 50').fetchall()
                    for row in dup:
                        if set(re.findall(r'\w+',text.lower())) & set(re.findall(r'\w+',row['description'].lower())):prior.append(row['description'])
                    agent=run_agent(c,case_id,text,[],'requester'); result=agent['classification']; question=agent['question'] or 'I have enough information to choose a next step. Is there a constraint or recent change I should account for?'
                    state=agent['state']; state['agent_provider']=agent['provider']; state['degraded_reason']=agent.get('degraded_reason','')
                    meta={k:agent.get(k) for k in ('provider','model','latency_ms','degraded_reason')}
                    status='clarifying' if not result['sufficient_context'] else ('investigating' if result['kind']=='bug' else 'clarifying')
                    c.execute('INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,sufficient,structured_state,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(case_id,title,text,result['kind'],status,self.user_id(),result['confidence'],result['rationale'],int(result['sufficient_context']),json.dumps(state),now(),now()))
                    record_telemetry(c,case_id,agent)
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'requester',self.user_id(),text,now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'agent','ResolveDesk',question,now()))
                    event(c,case_id,'classification','Request classified',json.dumps({'kind':result['kind'],'confidence':result['confidence'],'rationale':result['rationale'],'provider':meta,'similar_cases':[r['id'] for r in dup[:3]]}))
                    for item in knowledge(c,text): event(c,case_id,'knowledge','Relevant memory retrieved',json.dumps({'source':item['source'],'title':item['title'],'body':item['body'],'version':item.get('version'),'outdated':item.get('outdated'),'conflict':item.get('conflict')}))
                    event(c,case_id,'question','Context requested',question)
                    for call in agent.get('tool_trace',[]): event(c,case_id,'tool_call','Agent tool: '+call['name'],json.dumps(call,ensure_ascii=False))
                    return self.respond(201,full_case(c,case_id))
                m=re.fullmatch(r'/api/demo/([\w-]+)',path)
                if m:
                    slug=m.group(1)
                    if slug not in SCENARIOS:return self.respond(404,{'error':'Unknown demo scenario'})
                    title,text=SCENARIOS[slug]
                    case_id=uuid.uuid4().hex[:10]
                    agent=run_agent(c,case_id,text,[],'requester'); result=agent['classification']; question=agent['question'] or 'I have enough information to choose a next step. Is there a constraint or recent change I should account for?'
                    state=agent['state']; state['agent_provider']=agent['provider']; state['degraded_reason']=agent.get('degraded_reason','')
                    meta={k:agent.get(k) for k in ('provider','model','latency_ms','degraded_reason')}
                    status='investigating' if result['kind']=='bug' else 'clarifying'
                    c.execute('INSERT INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,sufficient,structured_state,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(case_id,title,text,result['kind'],status,self.user_id(),result['confidence'],result['rationale'],int(result['sufficient_context']),json.dumps(state),now(),now()))
                    record_telemetry(c,case_id,agent)
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'requester',self.user_id(),text,now()))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(case_id,'agent','ResolveDesk',question,now()))
                    event(c,case_id,'classification','Initial classification',json.dumps({'kind':result['kind'],'confidence':result['confidence'],'rationale':result['rationale'],'provider':meta}))
                    event(c,case_id,'question','Context requested',question)
                    for call in agent.get('tool_trace',[]): event(c,case_id,'tool_call','Agent tool: '+call['name'],json.dumps(call,ensure_ascii=False))
                    return self.respond(201,full_case(c,case_id))
                if path.endswith('/messages'):
                    m=re.fullmatch(r'/api/cases/([\w-]+)/messages',path)
                    if not m:return self.respond(404,{'error':'Route not found'})
                    cid=m.group(1); case=get_case(c,cid)
                    if not case:return self.respond(404,{'error':'Case not found'})
                    if self.role()=='requester' and case.get('owner_id')!=self.user_id():return self.respond(404,{'error':'Case not found'})
                    text=str(data.get('message','')).strip()
                    if not validate_message(text):return self.respond(400,{'error':'Message must be 2–1,200 characters.'})
                    author=str(data.get('author') or 'You')[:80]
                    # Agent prompts are not requester answers. Keep role-tagged history
                    # so acknowledgements cannot become evidence or duplicate reports.
                    actor_role=self.role() if self.role() in {'requester','product','engineer','admin'} else 'requester'
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,actor_role,author,text,now()))
                    human_messages=[r['body'] for r in c.execute("SELECT body FROM messages WHERE case_id=? AND role IN ('requester','product','engineer','admin') ORDER BY id",(cid,)).fetchall()]
                    requester_answers=human_messages[1:]
                    # Re-run the bounded tool agent from accumulated human evidence.
                    aggregate=case['description']+'\n'+'\n'.join(human_messages)
                    old_context=[r['body'] for r in c.execute("SELECT body FROM messages WHERE case_id=? AND role='agent' ORDER BY id",(cid,)).fetchall()]
                    agent=run_agent(c,cid,aggregate, human_messages+old_context,actor_role); record_telemetry(c,cid,agent); new=agent['classification']
                    state=agent['state']; state['agent_provider']=agent['provider']; state['degraded_reason']=agent.get('degraded_reason','')
                    meta={k:agent.get(k) for k in ('provider','model','latency_ms','degraded_reason')}
                    if new['kind']!=case['kind']:
                        event(c,cid,'reclassification','Classification revisited',json.dumps({'from':case['kind'],'to':new['kind'],'reason':new['rationale']}))
                    aggregate=case['description']+'\n'+'\n'.join(human_messages)
                    q=agent['question'] or 'I have enough information to choose a next step. Is there a constraint or recent change I should account for?'
                    c.execute('UPDATE cases SET kind=?,confidence=?,rationale=?,sufficient=?,structured_state=?,status=?,updated=? WHERE id=?',(new['kind'],new['confidence'],new['rationale'],int(new['sufficient_context']),json.dumps(state),'investigating' if new['kind']=='bug' else 'clarifying',now(),cid))
                    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,'agent','ResolveDesk',q,now()))
                    event(c,cid,'question','Follow-up',q)
                    event(c,cid,'classification','Agent decision revisited',json.dumps({'kind':new['kind'],'confidence':new['confidence'],'rationale':new['rationale'],'provider':meta}))
                    for call in agent.get('tool_trace',[]): event(c,cid,'tool_call','Agent tool: '+call['name'],json.dumps(call,ensure_ascii=False))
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
        if self.role()=='requester' and self.user_id()!=case.get('owner_id','anonymous'):
            return self.respond(404,{'error':'Case not found'})
        action=data.get('action'); actor=self.role()
        if action in ('approve_fix','approve_prd','create_ticket','stakeholder') and not self.require({'product','engineer','admin'}):return
        if action=='change_status' and data.get('status')!='resolved' and not self.require({'product','engineer','admin'}):return
        if action=='change_status' and data.get('status')=='resolved':
            requester_id=getattr(self,'user_id',lambda:'anonymous')()
            if requester_id!=case.get('owner_id','anonymous'):
                return self.respond(403,{'error':'Only the case owner can validate its outcome.'})
            if data.get('validated') is not True:
                return self.respond(400,{'error':'Requester validation must be explicit.'})
            delivered=c.execute("SELECT 1 FROM artifacts WHERE case_id=? AND status='delivered' AND kind IN ('patch','ticket','pull_request') LIMIT 1",(cid,)).fetchone()
            if case['status']!='in_progress' or not delivered:
                return self.respond(409,{'error':'Requester validation is available only after a fix or ticket is recorded as delivered.'})
        if action=='investigate':
            if case['kind'] not in {'bug','configuration'}:return self.respond(409,{'error':'Sandbox investigation requires a bug or configuration classification.'})
            from sandbox import reproduce
            payload=reproduce(cid,case['description'])
            state=case.get('structured_state') or {}
            state['sandbox_investigation']=payload
            c.execute('UPDATE cases SET structured_state=?,status=?,updated=? WHERE id=?',(json.dumps(state),'investigating',now(),cid))
            event(c,cid,'investigation','Disposable sandbox reproduction completed',json.dumps({'workspace_label':payload['workspace_label'],'observations':payload['observations'],'baseline_tests':{'ok':payload['baseline_tests']['ok'],'exit_code':payload['baseline_tests']['exit_code'],'output':payload['baseline_tests']['output'][-1800:]},'logs':payload['logs'],'safe_scope':payload['safe_scope']}))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('investigating',now(),cid))
        elif action=='propose_fix':
            if case['kind']!='bug':return self.respond(409,{'error':'A proposed code fix requires a bug classification.'})
            if not self.require({'engineer','admin'}):return
            result=run_sandbox_resolution(c,cid,actor)
            record_telemetry(c,cid,result)
            for call in result.get('tool_trace',[]):event(c,cid,'tool_call','Sandbox agent tool: '+call['name'],json.dumps(call,ensure_ascii=False))
            if result.get('ok'):event(c,cid,'patch','Sandbox patch passed real tests',json.dumps({'attempts':result['patch_attempts'],'tests':result['tests'],'diff':result['diff'][:10000]}))
        elif action=='run_tests':
            if not self.require({'engineer','admin'}):return
            from sandbox import run_tests
            tests=run_tests(cid)
            state=case.get('structured_state') or {}; state['sandbox_manual_test']=tests
            c.execute('UPDATE cases SET structured_state=?,updated=? WHERE id=?',(json.dumps(state),now(),cid))
            event(c,cid,'test_run','Real sandbox tests executed',json.dumps(tests))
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
            previous=case.get('prd') or {}
            payload['decisions']=list(dict.fromkeys((previous.get('decisions') if isinstance(previous.get('decisions'),list) else ([previous['decisions']] if previous.get('decisions') else []))+payload['decisions']))
            payload=save_prd_version(c,cid,payload,actor)
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('awaiting_approval',now(),cid))
            event(c,cid,'prd','Implementation-ready PRD draft generated',json.dumps(payload))
        elif action=='stakeholder':
            state=merge_stakeholder_position(case.get('conflict') or [],str(data.get('stakeholder','Stakeholder')),str(data.get('position','')))
            if len(str(data.get('position','')).strip())<2:return self.respond(400,{'error':'Add a position of at least 2 characters.'})
            from agent import detect_stakeholder_conflict
            review=detect_stakeholder_conflict(state['positions'])
            state.update(review);state['approved']=not state['conflict']
            c.execute('UPDATE cases SET conflict=?,updated=? WHERE id=?',(json.dumps(state),now(),cid))
            event(c,cid,'stakeholder','Stakeholder position recorded',json.dumps(state),actor)
            if state['conflict']:event(c,cid,'conflict','Conflict review is open',state.get('rationale','Approval is paused; all positions remain visible.'))
        elif action=='reconcile_conflict':
            if not self.require({'product','admin'}):return
            try: state=reconcile_stakeholder_conflict(case.get('conflict') or {},str(data.get('resolution','')),actor)
            except ValueError as e:return self.respond(400,{'error':str(e)})
            c.execute('UPDATE cases SET conflict=?,updated=? WHERE id=?',(json.dumps(state),now(),cid))
            event(c,cid,'reconciliation','Stakeholder conflict reconciled',json.dumps(state),actor)
            if case.get('prd'):
                payload=dict(case['prd']); payload.setdefault('decisions',[])
                if not isinstance(payload['decisions'],list):payload['decisions']=[payload['decisions']]
                payload['decisions'].append('Stakeholder agreement: '+state['resolution']['text'])
                payload=save_prd_version(c,cid,payload,actor)
        elif action=='approve_prd':
            case=get_case(c,cid)
            if not case['prd']:return self.respond(409,{'error':'Generate a PRD before review.'})
            if case.get('conflict') and case['conflict'].get('conflict'):return self.respond(409,{'error':'Resolve stakeholder conflict before approving the PRD.'})
            if data.get('approved') is not True:return self.respond(400,{'error':'Set approved=true to approve this PRD.'})
            version=int(case['prd'].get('version',1))
            if c.execute('SELECT 1 FROM tickets WHERE case_id=? AND prd_version=?',(cid,version)).fetchone():
                return self.respond(200,full_case(c,cid))
            event(c,cid,'approval','Stakeholder approved PRD',f'Approved by {actor}; decision preserved in the case history.')
            due=(datetime.now(timezone.utc)+timedelta(days=7)).date().isoformat()
            c.execute('INSERT INTO tickets(case_id,prd_version,title,description,owner,status,blockers,due_date,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)',(cid,version,case['title'],case['prd']['problem'],'Unassigned','open','[]',due,now(),now()))
            ticket_id=c.execute('SELECT last_insert_rowid() id').fetchone()['id']
            ticket={'ticket_id':ticket_id,'prd_version':version,'owner':'Unassigned','status':'open','blockers':[],'due_date':due}
            c.execute('INSERT INTO artifacts(case_id,kind,title,payload,status,created) VALUES(?,?,?,?,?,?)',(cid,'ticket','Engineering ticket',json.dumps(ticket),'open',now()))
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',('in_progress',now(),cid))
        elif action=='update_ticket':
            if not self.require({'product','engineer','admin'}):return
            ticket_id=data.get('ticket_id')
            ticket=c.execute('SELECT * FROM tickets WHERE id=? AND case_id=?',(ticket_id,cid)).fetchone() if ticket_id else c.execute('SELECT * FROM tickets WHERE case_id=? ORDER BY id DESC LIMIT 1',(cid,)).fetchone()
            if not ticket:return self.respond(404,{'error':'Ticket not found.'})
            owner=str(data.get('owner',ticket['owner'])).strip()[:80]
            status=str(data.get('status',ticket['status']))
            due=str(data.get('due_date',ticket['due_date'] or '')).strip()
            if not owner or status not in {'open','in_progress','blocked','done'}:return self.respond(400,{'error':'Provide a ticket owner and a valid status.'})
            if due:
                try:datetime.strptime(due,'%Y-%m-%d')
                except ValueError:return self.respond(400,{'error':'Due date must use YYYY-MM-DD.'})
            blockers=data.get('blockers',json.loads(ticket['blockers']))
            if isinstance(blockers,str):blockers=[v.strip() for v in blockers.split(',') if v.strip()]
            if not isinstance(blockers,list) or any(not isinstance(v,str) for v in blockers):return self.respond(400,{'error':'Blockers must be a list of text.'})
            blockers=[v.strip()[:300] for v in blockers if v.strip()]
            c.execute('UPDATE tickets SET owner=?,status=?,blockers=?,due_date=?,updated=? WHERE id=?',(owner,status,json.dumps(blockers),due,now(),ticket['id']))
            payload={'ticket_id':ticket['id'],'prd_version':ticket['prd_version'],'owner':owner,'status':status,'blockers':blockers,'due_date':due}
            c.execute("UPDATE artifacts SET payload=?,status=? WHERE case_id=? AND kind='ticket' AND json_extract(payload,'$.ticket_id')=?",(json.dumps(payload),status,cid,ticket['id']))
            event(c,cid,'ticket_updated','Engineering ticket updated',json.dumps(payload),actor)
        elif action=='correct_answer':
            if self.role()=='requester' and self.user_id()!=case.get('owner_id','anonymous'):
                return self.respond(403,{'error':'Only the case owner can add a correction.'})
            if not self.require({'requester','product','engineer','admin'}):return
            correction=str(data.get('correction','')).strip()
            if len(correction)<8:return self.respond(400,{'error':'A correction must contain at least 8 characters.'})
            changed=learn(c,cid,'Human correction: '+case['title'],correction,'human_correction',f'Human correction on case {cid} by {self.user_id()}',.95)
            c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,actor,self.user_id(),correction,now()))
            event(c,cid,'human_correction','Human correction saved to shared knowledge',json.dumps({'source_case':cid,'conflicting_entries':changed}),actor)
        elif action=='record_delivery':
            if not self.require({'engineer','admin'}):return
            artifact=c.execute("SELECT id FROM artifacts WHERE case_id=? AND kind IN ('patch','ticket','pull_request') AND status!='delivered' ORDER BY id DESC LIMIT 1",(cid,)).fetchone()
            if not artifact:return self.respond(409,{'error':'There is no pending fix or ticket to record as delivered.'})
            c.execute("UPDATE artifacts SET status='delivered' WHERE id=?",(artifact['id'],))
            c.execute("UPDATE cases SET status='in_progress',updated=? WHERE id=?",(now(),cid))
            event(c,cid,'delivery','Delivery recorded by engineer','A human recorded delivery in ResolveDesk; no external deployment or ticket integration is connected.',actor)
        elif action=='create_ticket':
            return self.respond(409,{'error':'Tickets are created only after stakeholder PRD approval.'})
        elif action=='change_status':
            status=str(data.get('status',''))
            if status not in ('clarifying','investigating','awaiting_approval','in_progress','escalated','resolved'):return self.respond(400,{'error':'Invalid status.'})
            if status=='resolved' and not data.get('validated'):return self.respond(409,{'error':'Requester validation is required before resolving.'})
            event(c,cid,'status','Case status updated',f'{case["status"]} → {status}. '+str(data.get('note',''))[:500],actor)
            c.execute('UPDATE cases SET status=?,updated=? WHERE id=?',(status,now(),cid))
            if status=='resolved' and data.get('successful') is True:
                learn(c,cid,'Resolved case: '+case['title'],case['description']+' Outcome validated by case owner: '+str(data.get('note','')),'resolved_case',f'Validated case {cid} on {datetime.now(timezone.utc).date().isoformat()}',.92)
                event(c,cid,'knowledge_learned','Validated outcome added to knowledge','Source and validation date are stored with this case.',actor)
            if status=='resolved' and data.get('successful') is False:
                c.execute('UPDATE cases SET status=? WHERE id=?',('investigating',cid)); event(c,cid,'reopened','Resolution did not address the issue','Requester feedback reopened the case.',actor)
        else:return self.respond(400,{'error':'Unknown action'})
        return self.respond(200,full_case(c,cid))

if __name__=='__main__':
    init_db()
    from auth import configure_users
    with connect() as c:configure_users(c)
    import threading
    def scheduler_loop():
        from scheduler import tick
        while True:
            try:
                with connect() as connection: tick(connection)
            except Exception: log.exception('Scheduler pass failed')
            time.sleep(60)
    threading.Thread(target=scheduler_loop,daemon=True,name='resolvedesk-scheduler').start()
    host=os.environ.get('HOST','127.0.0.1'); port=int(os.environ.get('PORT','8000'))
    log.info('ResolveDesk listening at http://%s:%d',host,port)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
