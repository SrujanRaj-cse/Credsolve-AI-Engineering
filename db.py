import json, os, sqlite3, time
from pathlib import Path

DB_PATH = Path(os.environ.get('RESOLVEDESK_DB', Path(__file__).parent / 'data' / 'resolvedesk.sqlite3'))

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=8)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    return c

def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'medium', requester TEXT NOT NULL DEFAULT 'You', confidence REAL NOT NULL, rationale TEXT NOT NULL, sufficient INTEGER NOT NULL DEFAULT 0, prd TEXT, conflict TEXT, created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, role TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, kind TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL, actor TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS artifacts(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, kind TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL DEFAULT .8, created REAL NOT NULL);
        ''')
        if not c.execute('SELECT 1 FROM knowledge LIMIT 1').fetchone():
            samples = [
             ('Collection dashboard reconciliation', 'Daily collections can lag the ledger by up to 15 minutes. Compare settled_at in UTC and exclude reversed payments. Source: sandbox runbook.', 'runbook', 'Operations runbook v2'),
             ('Dialer calling window policy', 'Default outbound calling window is 08:00–19:00 local customer time. Overrides require compliance approval per segment. Source: sandbox policy.', 'business_rule', 'Compliance policy sample'),
             ('Agent productivity discovery', 'Historical PRD pattern: identify a specific agent workflow and quality guardrail before proposing automation.', 'prd', 'Historical PRD sample'),
            ]
            c.executemany('INSERT INTO knowledge(title,body,kind,source,created) VALUES(?,?,?,?,?)', [(a,b,k,s,time.time()) for a,b,k,s in samples])

def row_dict(row):
    if not row: return None
    d = dict(row)
    for key in ('confidence',):
        if key in d: d[key] = round(float(d[key]),2)
    for key in ('sufficient',):
        if key in d: d[key] = bool(d[key])
    for key in ('prd','conflict'):
        if d.get(key):
            try: d[key] = json.loads(d[key])
            except (ValueError, TypeError): pass
    return d
