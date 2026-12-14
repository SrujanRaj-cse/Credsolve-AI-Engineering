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
        CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'medium', requester TEXT NOT NULL DEFAULT 'You', owner_id TEXT NOT NULL DEFAULT 'anonymous', confidence REAL NOT NULL, rationale TEXT NOT NULL, sufficient INTEGER NOT NULL DEFAULT 0, prd TEXT, conflict TEXT, structured_state TEXT, created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, role TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, kind TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL, actor TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS artifacts(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, kind TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL DEFAULT .8, created REAL NOT NULL, version INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'active', conflict INTEGER NOT NULL DEFAULT 0, last_verified REAL, case_id TEXT);
        CREATE TABLE IF NOT EXISTS prd_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, version INTEGER NOT NULL, payload TEXT NOT NULL, actor TEXT NOT NULL, created REAL NOT NULL, UNIQUE(case_id,version));
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, prd_version INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, owner TEXT NOT NULL DEFAULT 'Unassigned', status TEXT NOT NULL DEFAULT 'open', blockers TEXT NOT NULL DEFAULT '[]', due_date TEXT, created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(case_id,prd_version));
        CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, display_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('requester','product','engineer','admin')), password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE, expires REAL NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS telemetry(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE, kind TEXT NOT NULL, name TEXT NOT NULL, provider TEXT, model TEXT, latency_ms INTEGER, input_tokens INTEGER, output_tokens INTEGER, cost_usd REAL, error TEXT, detail TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL);
        ''')
        # Upgrade databases created before owner-scoped validation was introduced.
        columns = {r['name'] for r in c.execute('PRAGMA table_info(cases)')}
        if 'owner_id' not in columns:
            c.execute("ALTER TABLE cases ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'anonymous'")
        if 'structured_state' not in columns:
            c.execute('ALTER TABLE cases ADD COLUMN structured_state TEXT')
        knowledge_columns={r['name'] for r in c.execute('PRAGMA table_info(knowledge)')}
        for name,ddl in [('version','INTEGER NOT NULL DEFAULT 1'),('status',"TEXT NOT NULL DEFAULT 'active'"),('conflict','INTEGER NOT NULL DEFAULT 0'),('last_verified','REAL'),('case_id','TEXT')]:
            if name not in knowledge_columns:c.execute(f'ALTER TABLE knowledge ADD COLUMN {name} {ddl}')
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
    for key in ('prd','conflict','structured_state'):
        if d.get(key):
            try: d[key] = json.loads(d[key])
            except (ValueError, TypeError): pass
    return d
