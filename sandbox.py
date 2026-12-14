"""Disposable sandbox lifecycle and real evidence collection for Phase 3."""
from __future__ import annotations
import difflib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

PROJECT=Path(__file__).parent
SOURCE=(PROJECT/'sandbox_app').resolve()
WORK_ROOT=(Path('/tmp')/'resolvedesk-sandboxes').resolve()
WORKER=PROJECT/'sandbox_worker.py'

def _sandbox_env():
    """A fixed child-process environment that intentionally excludes application secrets."""
    env={'PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8','LC_ALL':'C.UTF-8','TZ':'UTC'}
    if os.name=='nt':env['SYSTEMROOT']=os.environ.get('SYSTEMROOT','')
    return env

def _worker(case_id, operation, payload=None, timeout=20):
    root=ensure_workspace(case_id); request={'operation':operation,'root':str(root),**(payload or {})}
    try:
        proc=subprocess.run([sys.executable,'-I',str(WORKER)],input=json.dumps(request),cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,env=_sandbox_env())
        if proc.returncode: return {'ok':False,'error':proc.stderr[-1500:] or f'Sandbox worker exited {proc.returncode}'}
        return json.loads(proc.stdout)
    except (subprocess.TimeoutExpired,ValueError) as exc:return {'ok':False,'error':f'Sandbox worker failed: {str(exc)[:300]}'}

def workdir(case_id):
    safe=re.sub(r'[^a-zA-Z0-9_-]','_',case_id)[:80]
    return WORK_ROOT/safe

def ensure_workspace(case_id, reset=False):
    target=workdir(case_id)
    if reset and target.exists():shutil.rmtree(target)
    if not target.exists():
        WORK_ROOT.mkdir(parents=True,exist_ok=True)
        shutil.copytree(SOURCE,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc','sandbox.sqlite3','sandbox.jsonl'))
    return target

def safe_file(case_id, relative):
    root=ensure_workspace(case_id).resolve(); path=(root/str(relative)).resolve()
    if root not in path.parents or not path.is_file():raise ValueError('Path must name an existing file inside this case sandbox')
    return path

def run_tests(case_id, timeout=40):
    root=ensure_workspace(case_id)
    try:
        proc=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,env=_sandbox_env())
        return {'ok':proc.returncode==0,'exit_code':proc.returncode,'output':proc.stdout[-12000:],'command':'python -m unittest discover -s tests -v'}
    except subprocess.TimeoutExpired as exc:
        output=(exc.stdout or '')
        if isinstance(output,bytes):output=output.decode(errors='replace')
        return {'ok':False,'exit_code':124,'output':(output+'\nSandbox test command timed out after '+str(timeout)+' seconds.')[-12000:],'command':'python -m unittest discover -s tests -v'}

def reproduce(case_id, text):
    root=ensure_workspace(case_id,reset=True)
    result=_worker(case_id,'reproduce',{'text':str(text)},timeout=30)
    if not result.get('ok'):return {'workspace_label':'Disposable sandbox copy','sandbox_path':str(root),'observations':[],'baseline_tests':run_tests(case_id),'code_excerpt':'','logs':read_logs(case_id,''),'safe_scope':'Sandbox worker failed in a child process with a minimal environment.','error':result.get('error')}
    observations=result['observations']
    tests=run_tests(case_id)
    source=(root/'application.py').read_text()
    return {'workspace_label':'Disposable sandbox copy; isolated subprocess','sandbox_path':str(root),'observations':observations,'baseline_tests':tests,'code_excerpt':source[:10000],'logs':read_logs(case_id,''),'safe_scope':'Copied sandbox_app only; reproduction and application API calls ran in a separate child process with a minimal environment. Project source and production systems were not modified.'}

def read_logs(case_id, query):
    path=ensure_workspace(case_id)/'sandbox.jsonl'
    if not path.exists():return {'entries':[],'message':'No sandbox API requests have been logged yet.'}
    lines=path.read_text(encoding='utf-8').splitlines(); query=str(query).lower()
    selected=[line for line in lines if not query or query in line.lower()]
    return {'entries':selected[-30:],'total_matches':len(selected)}

def api_query(case_id, method, path, query=None):
    if method.upper()!='GET':return {'ok':False,'error':'Only read-only GET calls are permitted in the sandbox API.'}
    if path not in {'/health','/collections/total','/calls/allowed'}:return {'ok':False,'error':'Sandbox API path is not allowlisted.'}
    return _worker(case_id,'api_call',{'method':method,'path':path,'query':query or {}},timeout=10)

def query_db(case_id, table, limit=20):
    import sqlite3
    if table not in {'settlements','policy'}:return {'ok':False,'error':'Sandbox table is not allowlisted.'}
    root=ensure_workspace(case_id); db=root/'sandbox.sqlite3'
    if not db.exists():return {'ok':False,'error':'Sandbox database is not initialized. Reproduce an API request first.'}
    con=sqlite3.connect(f'file:{db}?mode=ro',uri=True); con.row_factory=sqlite3.Row
    try:return {'ok':True,'read_only':True,'rows':[dict(r) for r in con.execute(f'SELECT * FROM {table} LIMIT ?', (max(1,min(50,int(limit))),))]}
    finally:con.close()

def apply_replacement(case_id, relative, content):
    if relative!='application.py':return {'ok':False,'error':'Only sandbox application.py can be patched; test files are protected.'}
    if not isinstance(content,str) or len(content)>50000:return {'ok':False,'error':'Replacement must be text under 50 KB.'}
    path=safe_file(case_id,relative)
    old=path.read_text(encoding='utf-8')
    path.write_text(content,encoding='utf-8')
    return {'ok':True,'path':relative,'changed':old!=content,'diff':'\n'.join(difflib.unified_diff(old.splitlines(),content.splitlines(),fromfile='a/'+relative,tofile='b/'+relative,lineterm=''))[:20000]}

def diff_from_source(case_id):
    root=ensure_workspace(case_id)
    before=(SOURCE/'application.py').read_text().splitlines()
    after=(root/'application.py').read_text().splitlines()
    return '\n'.join(difflib.unified_diff(before,after,fromfile='a/sandbox_app/application.py',tofile='b/sandbox_app/application.py',lineterm=''))
