"""Minimal-environment child runner for untrusted disposable sandbox code."""
import importlib.util, json, sys
from pathlib import Path

def load_app(root):
    root=Path(root).resolve()
    sys.path.insert(0,str(root))
    spec=importlib.util.spec_from_file_location('resolvedesk_sandbox_child',root/'application.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module,root

def run(request):
    app,root=load_app(request['root']);db=str(root/'sandbox.sqlite3');log=str(root/'sandbox.jsonl')
    app.connect(db).close()
    operation=request.get('operation')
    if operation=='api_call':
        status,response=app.api_call(db,request.get('method','GET'),request.get('path',''),request.get('query') or {},log_path=log)
        return {'ok':status<400,'status':status,'response':response}
    if operation=='reproduce':
        text=str(request.get('text','')).lower();observations=[]
        if any(word in text for word in ('collection','ledger','dashboard','total','number','payment')):
            status,response=app.api_call(db,'GET','/collections/total',{'date':'2026-06-01','timezone':'Asia/Kolkata'},log_path=log)
            observations.append({'operation':'GET /collections/total?date=2026-06-01&timezone=Asia/Kolkata','http_status':status,'response':response,'expected_from_seeded_settled_rows_cents':10400})
        if any(word in text for word in ('7 pm','7pm','call','dial','policy')):
            status,response=app.api_call(db,'GET','/calls/allowed',{'at':'2026-06-01T19:05:00+05:30','timezone':'Asia/Kolkata'},log_path=log)
            observations.append({'operation':'GET /calls/allowed at 19:05 Asia/Kolkata','http_status':status,'response':response})
        return {'ok':True,'observations':observations}
    raise ValueError('Unknown sandbox worker operation')

if __name__=='__main__':
    try:print(json.dumps(run(json.load(sys.stdin)),ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({'ok':False,'error':f'{type(exc).__name__}: {str(exc)[:500]}'}));sys.exit(1)
