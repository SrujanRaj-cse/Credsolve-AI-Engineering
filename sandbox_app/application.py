"""Small local collections and dialer API used only inside disposable copies."""
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import json, sqlite3, time as clock

def connect(db_path):
    c=sqlite3.connect(db_path); c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS settlements(id INTEGER PRIMARY KEY, settled_at TEXT NOT NULL, amount_cents INTEGER NOT NULL, status TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS policy(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    if not c.execute('SELECT 1 FROM settlements').fetchone():
        c.executemany('INSERT INTO settlements(settled_at,amount_cents,status) VALUES(?,?,?)',[
            ('2026-05-31T20:00:00+00:00',500,'settled'),
            ('2026-05-31T21:00:00+00:00',2000,'reversed'),
            ('2026-06-01T08:00:00+00:00',9900,'settled'),
            ('2026-06-01T21:00:00+00:00',4000,'settled'),
        ])
        c.execute("INSERT OR IGNORE INTO policy(key,value) VALUES('calling_end_hour','19')")
        c.commit()
    return c

def collection_total(db_path, local_date, tz_name='Asia/Kolkata'):
    """Return settled cents for a local calendar day. This baseline has a timezone bug."""
    c=connect(db_path)
    try:
        # BUG: compares the UTC calendar date to the requested local date.
        row=c.execute("SELECT COALESCE(SUM(amount_cents),0) total FROM settlements WHERE status='settled' AND substr(settled_at,1,10)=?",(local_date,)).fetchone()
        return {'date':local_date,'timezone':tz_name,'total_cents':row['total']}
    finally:c.close()

def call_allowed(db_path, timestamp, tz_name='Asia/Kolkata'):
    c=connect(db_path)
    try:
        end_hour=int(c.execute("SELECT value FROM policy WHERE key='calling_end_hour'").fetchone()[0])
    finally:c.close()
    local=datetime.fromisoformat(timestamp)
    if local.tzinfo is None: local=local.replace(tzinfo=ZoneInfo(tz_name))
    else: local=local.astimezone(ZoneInfo(tz_name))
    allowed=8 <= local.hour < end_hour
    return {'allowed':allowed,'local_time':local.isoformat(),'policy_end_hour':end_hour,'reason':'Within configured calling window' if allowed else 'Outside configured calling window'}

def api_call(db_path, method, path, query=None, body=None, log_path=None):
    query=query or {}; method=method.upper()
    if method!='GET': result=(405,{'error':'Sandbox API is read-only'})
    elif path=='/health':result=(200,{'ok':True,'database':'sandbox SQLite'})
    elif path=='/collections/total':result=(200,collection_total(db_path,str(query.get('date','')),str(query.get('timezone','Asia/Kolkata'))))
    elif path=='/calls/allowed':result=(200,call_allowed(db_path,str(query.get('at','')),str(query.get('timezone','Asia/Kolkata'))))
    else:result=(404,{'error':'Unknown sandbox endpoint'})
    if log_path:
        Path(log_path).parent.mkdir(parents=True,exist_ok=True)
        with Path(log_path).open('a',encoding='utf-8') as f:f.write(json.dumps({'at':clock.time(),'method':method,'path':path,'status':result[0],'response':result[1]})+'\n')
    return result

class Handler:
    """Small testable HTTP handler factory; deployment is limited to loopback."""
    @staticmethod
    def create(db_path, log_path):
        from http.server import BaseHTTPRequestHandler
        from urllib.parse import urlparse,parse_qs
        class APIHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                u=urlparse(self.path); query={k:v[0] for k,v in parse_qs(u.query).items()}
                status,data=api_call(db_path,'GET',u.path,query,log_path=log_path)
                raw=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
            def log_message(self,*args):pass
        return APIHandler
