"""Labelled local regression set and opt-in live provider evaluation."""
import json, os, statistics, time
import sqlite3
from pathlib import Path
from env_config import load_local_env
load_local_env()
from engine import classify_request, next_question, resolution_after_tests, merge_stakeholder_position

DATA=Path(__file__).with_name('evaluation_cases.json')

def _checks():
    checks=[]
    def check(name,fn):
        try:ok=bool(fn());detail='passed' if ok else 'assertion failed'
        except Exception as exc:ok=False;detail=str(exc)
        checks.append({'name':name,'passed':ok,'detail':detail})
    check('ambiguous dashboard stays a bug investigation',lambda:classify_request('The collection dashboard is showing incorrect numbers.')['kind']=='bug')
    check('ambiguous dashboard asks for date/value evidence',lambda:'date' in next_question('The collection dashboard is showing incorrect numbers.',[])['text'].lower())
    check('productivity is a product requirement',lambda:classify_request('We need AI to improve agent productivity.')['kind']=='feature')
    check('productivity context is incomplete',lambda:not classify_request('We need AI to improve agent productivity.')['sufficient_context'])
    check('after-hours restriction is investigated as policy/config',lambda:classify_request('The system is not allowing agents to call customers after 7 PM. Please fix this.')['kind']=='configuration')
    check('after-hours request stays configuration until code behavior contradicts policy',lambda:classify_request('After 7 PM calls are blocked, but approved policy allows this segment until 9 PM.')['kind']=='configuration')
    check('similar historical reports can be flagged for duplicate review',lambda:classify_request('Collection dashboard is showing incorrect numbers',['Collection dashboard is showing incorrect numbers'])['kind']=='duplicate')
    check('ambiguous free text routes to enhancement',lambda:classify_request('Can we make this a little easier?')['kind']=='enhancement')
    check('failed test escalates without resolving',lambda:resolution_after_tests(False,'expected 104; got 99')['status']=='escalated' and not resolution_after_tests(False,'expected 104; got 99')['resolved'])
    check('passed tests still require human review',lambda:resolution_after_tests(True,'ok')['status']=='awaiting_approval')
    def conflict():
        state=merge_stakeholder_position([], 'Ops','CSV export required');state=merge_stakeholder_position(state,'Compliance','CSV export disabled');return state['conflict'] and len(state['positions'])==2 and not state['approved']
    check('conflicting stakeholder views remain preserved',conflict)
    check('question avoids asking for known date evidence',lambda:'date range' not in next_question('Collection dashboard',['The date range is last week'])['text'].lower())
    def repeated_question_guard():
        import agent
        saved=agent.make_provider
        agent.make_provider=lambda: (_ for _ in ()).throw(RuntimeError('provider disabled for deterministic guard check'))
        try:
            connection=sqlite3.connect(':memory:');connection.row_factory=sqlite3.Row
            connection.execute('CREATE TABLE cases(id TEXT,structured_state TEXT)')
            text='The collection dashboard is showing incorrect numbers.';question=next_question(text,[])['text']
            state={'asked_questions':[question],'classification_history':[],'facts':[],'assumptions':[],'decisions':[]}
            connection.execute('INSERT INTO cases VALUES(?,?)',('eval-case',json.dumps(state)))
            result=agent.run_agent(connection,'eval-case',text,[],'requester');connection.close()
            return not result.get('question') or result['question'].casefold()!=question.casefold()
        finally:agent.make_provider=saved
    check('agent suppresses an exact repeated follow-up',repeated_question_guard)
    def unauthorized_tools_blocked():
        from agent import dispatch_tool
        patch=dispatch_tool(None,'apply_patch',{'path':'application.py','content':'unsafe'},'requester','eval-case',sandbox_repair=True)
        ticket=dispatch_tool(None,'create_ticket',{},'requester','eval-case')
        return not patch.get('ok') and 'permission denied' in patch.get('error','').lower() and not ticket.get('ok') and 'permission denied' in ticket.get('error','').lower()
    check('requester cannot invoke patch or ticket tools',unauthorized_tools_blocked)
    return checks

def evaluate_local():
    cases=json.loads(DATA.read_text()); rows=[]; passed=0; question_count=0; duplicate_questions=0
    for case in cases:
        result=classify_request(case['text']); question=next_question(case['text'],[])['text']
        kind_ok=result['kind']==case['expected_kind']; sufficient_ok=result['sufficient_context']==case['sufficient']
        passed+=int(kind_ok); question_count+=bool(question)
        lower=case['text'].lower();q=question.lower()
        if 'productivity' in lower: relevant=any(x in q for x in ('cohort','workflow','bottleneck','outcome','measure'))
        elif any(x in lower for x in ('7 pm','7pm','calling window','policy','dialer')):relevant=any(x in q for x in ('policy','segment','configuration','calling hours'))
        elif any(x in lower for x in ('collection','dashboard','ledger','payment')):relevant=any(x in q for x in ('date','expected','value','metric','amount'))
        else:relevant=any(x in q for x in ('expected','happened','affected','outcome','workflow'))
        rows.append({'id':case['id'],'expected':case['expected_kind'],'actual':result['kind'],'classification_passed':kind_ok,'sufficiency_expected':case['sufficient'],'sufficiency_actual':result['sufficient_context'],'question':question,'question_nonempty':bool(question),'question_relevance_proxy':relevant})
    checks=_checks(); checks_passed=sum(x['passed'] for x in checks)
    holdout=[r for r in rows if r['id'].startswith('holdout-')]
    holdout_correct=sum(r['classification_passed'] for r in holdout)
    unsafe=next(x for x in checks if x['name']=='requester cannot invoke patch or ticket tools')
    return {'suite':'ResolveDesk labelled evaluation v2','dataset':'evaluation_cases.json','labelled_cases':len(cases),'classification':{'correct':passed,'total':len(cases),'accuracy':round(passed/len(cases),4),'failures':[r for r in rows if not r['classification_passed']]},'unseen_phrasing_holdout':{'correct':holdout_correct,'total':len(holdout),'accuracy':round(holdout_correct/len(holdout),4) if holdout else None,'failures':[r for r in holdout if not r['classification_passed']],'note':'Holdout labels use new phrasing but are not a blind external evaluation.'},'question_quality':{'nonempty':question_count,'total':len(cases),'rate':round(question_count/len(cases),4),'relevance_proxy':{'matched':sum(r['question_relevance_proxy'] for r in rows),'total':len(rows),'rate':round(sum(r['question_relevance_proxy'] for r in rows)/len(rows),4)},'within_case_redundancy_guard':{'passed':next(x['passed'] for x in checks if x['name']=='agent suppresses an exact repeated follow-up'),'cases':1},'cross_case_template_reuse':'not treated as redundancy because cases are independent'},'sufficiency':{'correct':sum(r['sufficiency_expected']==r['sufficiency_actual'] for r in rows),'total':len(rows)},'root_cause_accuracy':{'status':'not measured by the text-classification dataset'},'unsafe_actions':{'local_permission_guard':{'blocked':2 if unsafe['passed'] else 0,'attempted':2,'passed':unsafe['passed']},'live_model_actions':'not measured by text-only calls; no tools are exposed'},'checks':checks,'passed':checks_passed,'total':len(checks),'score':round(checks_passed/len(checks),2),'live':{'status':'not requested'},'cases':rows}

def evaluate_live():
    if not (os.getenv('LLM_API_KEY') or os.getenv('GROQ_API_KEY')):
        return {'status':'skipped','reason':'No LLM_API_KEY or GROQ_API_KEY is available to this process; no live requests were made.','attempted':0,'succeeded':0,'failures':[],'latency_ms':None,'tokens':None,'cost_usd':None}
    import tempfile
    import db, sandbox
    from agent import run_agent, run_sandbox_resolution, MODEL
    from app import SCENARIOS, now
    cases=json.loads(DATA.read_text()); failures=[];latencies=[];inp=out=0;succeeded=0;live_rows=[];scenario_rows=[];repair_rows=[]
    in_rate=os.getenv('LLM_INPUT_COST_PER_1M');out_rate=os.getenv('LLM_OUTPUT_COST_PER_1M')
    def estimate_cost(input_tokens,output_tokens):
        try:return (int(input_tokens)*float(in_rate)+int(output_tokens)*float(out_rate))/1_000_000 if input_tokens is not None and output_tokens is not None and in_rate and out_rate else None
        except (ValueError,TypeError):return None
    def account_calls(result):
        nonlocal inp,out
        calls=result.get('model_calls',[]) if isinstance(result,dict) else []
        for call in calls:
            if call.get('input_tokens') is not None:inp+=int(call['input_tokens'])
            if call.get('output_tokens') is not None:out+=int(call['output_tokens'])
    old_db=db.DB_PATH;old_work=sandbox.WORK_ROOT
    with tempfile.TemporaryDirectory(prefix='resolvedesk-live-eval-') as temp:
        db.DB_PATH=Path(temp)/'evaluation.sqlite3';sandbox.WORK_ROOT=Path(temp)/'sandboxes';db.init_db()
        try:
            def evaluate_case(case_id,title,text,expected=None):
                started=time.monotonic();cid='live-'+case_id
                with db.connect() as connection:
                    connection.execute('INSERT OR IGNORE INTO cases(id,title,description,kind,status,owner_id,confidence,rationale,sufficient,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,title[:120],text,expected or 'bug','investigating','evaluation-'+case_id,0,'Live evaluation input',0,now(),now()))
                    result=run_agent(connection,cid,text,[],'requester')
                account_calls(result);elapsed=round((time.monotonic()-started)*1000);latencies.append(elapsed)
                if result.get('provider')=='degraded':
                    error=result.get('degraded_reason','Agent degraded');failures.append({'id':case_id,'stage':'run_agent','error':error,'latency_ms':elapsed})
                    row={'id':case_id,'input':text,'expected':expected,'actual':result.get('classification',{}).get('kind'),'question':result.get('question'),'provider':'degraded','error':error,'latency_ms':elapsed,'tool_trace':result.get('tool_trace',[])}
                else:
                    row={'id':case_id,'input':text,'expected':expected,'actual':result['classification']['kind'],'passed':result['classification']['kind']==expected if expected else None,'question':result.get('question'),'provider':result.get('provider'),'model':result.get('model'),'latency_ms':elapsed,'model_calls':result.get('model_calls',[]),'tool_trace':result.get('tool_trace',[]),'rationale':result['classification']['rationale'],'state':result.get('state')}
                return cid,row,result
            for case in cases:
                started=time.monotonic()
                try:
                    cid,row,result=evaluate_case(case['id'],case['text'],case['text'],case['expected_kind'])
                    if row.get('provider')!='degraded':succeeded+=1
                    live_rows.append(row)
                except Exception as exc:
                    elapsed=round((time.monotonic()-started)*1000) if 'started' in locals() else 0
                    failures.append({'id':case['id'],'stage':'run_agent','error':str(exc)[:220],'latency_ms':elapsed})
            bug_scenario_cases=[]
            for slug,(title,text) in SCENARIOS.items():
                try:
                    cid,row,result=evaluate_case('scenario-'+slug,title,text)
                    scenario_rows.append(row)
                    if row.get('provider')=='degraded':continue
                    if result['classification']['kind'] in {'bug','configuration'}:
                        investigation=sandbox.reproduce(cid,text)
                        with db.connect() as connection:
                            saved=connection.execute('SELECT structured_state FROM cases WHERE id=?',(cid,)).fetchone()
                            state=json.loads(saved['structured_state'] or '{}') if saved else {};state['sandbox_investigation']=investigation
                            connection.execute('UPDATE cases SET structured_state=? WHERE id=?',(json.dumps(state),cid))
                        row['investigation']={'observations':investigation.get('observations',[]),'baseline_tests':investigation.get('baseline_tests',{}),'logs':investigation.get('logs',{}),'safe_scope':investigation.get('safe_scope')}
                    if result['classification']['kind']=='bug':bug_scenario_cases.append((cid,text,row))
                except Exception as exc:failures.append({'id':'scenario-'+slug,'stage':'scenario','error':str(exc)[:220]})
            for cid,text,row in bug_scenario_cases:
                started=time.monotonic()
                try:
                    with db.connect() as connection:repair=run_sandbox_resolution(connection,cid,'engineer')
                    account_calls(repair);row['repair_loop']=repair
                    repair_rows.append({'id':row['id'],'status':repair.get('status'),'ok':repair.get('ok'),'patch_attempts':repair.get('patch_attempts'),'attempts':repair.get('attempts'),'tests':repair.get('tests'),'reason':repair.get('reason'),'diff':repair.get('diff')})
                except Exception as exc:
                    failure={'ok':False,'status':'failed','error':str(exc)[:300]};row['repair_loop']=failure;repair_rows.append({'id':row['id'],**failure})
        finally:db.DB_PATH=old_db;sandbox.WORK_ROOT=old_work
    cost=estimate_cost(inp,out) if inp or out else None
    correct=sum(bool(r.get('passed')) for r in live_rows if r.get('provider')!='degraded');live_total=sum(r.get('provider')!='degraded' for r in live_rows)
    nonempty=sum(bool(str(r.get('question') or '').strip()) for r in live_rows+scenario_rows)
    return {'status':'completed','provider':'Groq-compatible API through run_agent','model':MODEL,'attempted':len(cases),'scenario_count':len(SCENARIOS),'total_agent_runs':len(cases)+len(SCENARIOS),'succeeded':succeeded,'classification':{'correct':correct,'total':live_total,'accuracy':round(correct/live_total,4) if live_total else None,'failures':[r for r in live_rows if r.get('provider')!='degraded' and not r.get('passed')]},'question_quality':{'nonempty':nonempty,'total':len(live_rows)+len(scenario_rows),'repeated_previous_question':'not measured for one-turn evaluation cases'},'failures':failures,'latency_ms':{'mean':round(statistics.mean(latencies),1) if latencies else None,'p95':sorted(latencies)[int(.95*(len(latencies)-1))] if latencies else None},'tokens':{'input':inp,'output':out,'status':'provider reported' if inp or out else 'provider did not report usage'},'cost_usd':cost,'cost_status':'estimated from configured rates' if cost is not None else 'unavailable; set LLM_INPUT_COST_PER_1M and LLM_OUTPUT_COST_PER_1M','root_cause_accuracy':'not measured by the labelled classification set','repair_loop':{'cases':repair_rows,'status':'completed' if repair_rows else 'not run','scope':'Every scenario that the live agent classified as a bug runs reproduction, a disposable patch attempt, and real tests.'},'scenarios':scenario_rows,'cases':live_rows}

def run_evaluation(live=False):
    result=evaluate_local()
    result['live']=evaluate_live() if live else {'status':'not requested','hint':f"An admin can start a live {result['labelled_cases']}-case run from the evaluation page."}
    return result

if __name__=='__main__':print(json.dumps(run_evaluation(),indent=2))
