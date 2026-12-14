"""Password authentication and opaque, server-side sessions for ResolveDesk."""
import hashlib, hmac, json, os, secrets, time

ROLES={'requester','product','engineer','admin'}
SESSION_SECONDS=12*60*60
DEMO_ACCOUNTS={
    'requester.test':{'name':'Test Requester','role':'requester','password':'Test-Requester-2026!'},
    'product.test':{'name':'Test Product','role':'product','password':'Test-Product-2026!'},
    'engineer.test':{'name':'Test Engineer','role':'engineer','password':'Test-Engineer-2026!'},
    'admin.test':{'name':'Test Admin','role':'admin','password':'Test-Admin-2026!'},
}

def demo_credentials():
    """Return fixed local test credentials only when explicitly enabled."""
    if os.environ.get('RESOLVEDESK_DEMO_AUTH')!='1':return []
    return [{'username':username,**account} for username,account in DEMO_ACCOUNTS.items()]

def hash_password(password, salt=None):
    salt=salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,240000)
    return salt.hex()+':'+digest.hex()

def verify_password(password, encoded):
    try:salt,digest=encoded.split(':',1); expected=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),240000).hex();return hmac.compare_digest(expected,digest)
    except (ValueError,TypeError):return False

def configure_users(connection,raw=None):
    """Import accounts from RESOLVEDESK_USERS JSON; passwords are never stored plaintext."""
    raw=os.environ.get('RESOLVEDESK_USERS','{}') if raw is None else raw
    try:users=json.loads(raw)
    except ValueError as exc:raise ValueError('RESOLVEDESK_USERS must be valid JSON') from exc
    if not isinstance(users,dict):raise ValueError('RESOLVEDESK_USERS must be a JSON object keyed by username')
    for username,item in users.items():
        if not isinstance(item,dict) or item.get('role') not in ROLES or not isinstance(item.get('password'),str) or len(item['password'])<12:
            raise ValueError(f'Account {username!r} requires a valid role and password of at least 12 characters')
        username=str(username).strip().lower()[:80]
        if not username:continue
        connection.execute('DELETE FROM sessions WHERE username=?',(username,))
        connection.execute('INSERT INTO users(username,display_name,role,password_hash,active,created) VALUES(?,?,?,?,1,?) ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,role=excluded.role,password_hash=excluded.password_hash,active=1',(username,str(item.get('name') or username)[:100],item['role'],hash_password(item['password']),time.time()))
    if os.environ.get('RESOLVEDESK_DEMO_AUTH')=='1':
        for username,item in DEMO_ACCOUNTS.items():
            connection.execute('DELETE FROM sessions WHERE username=?',(username,))
            connection.execute('INSERT INTO users(username,display_name,role,password_hash,active,created) VALUES(?,?,?,?,1,?) ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,role=excluded.role,password_hash=excluded.password_hash,active=1',(username,item['name'],item['role'],hash_password(item['password']),time.time()))

def authenticate(connection,username,password):
    row=connection.execute('SELECT * FROM users WHERE username=? AND active=1',(str(username).strip().lower()[:80],)).fetchone()
    if not row or not verify_password(str(password),row['password_hash']):return None
    token=secrets.token_urlsafe(32); now=time.time()
    connection.execute('DELETE FROM sessions WHERE expires<=?',(now,))
    connection.execute('INSERT INTO sessions(token_hash,username,expires,created) VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),row['username'],now+SESSION_SECONDS,now))
    return {'token':token,'username':row['username'],'name':row['display_name'],'role':row['role'],'expires':now+SESSION_SECONDS}

def session_identity(connection,token):
    if not token:return None
    digest=hashlib.sha256(token.encode()).hexdigest(); now=time.time()
    row=connection.execute('SELECT u.username,u.display_name,u.role,s.expires FROM sessions s JOIN users u ON u.username=s.username WHERE s.token_hash=? AND s.expires>? AND u.active=1',(digest,now)).fetchone()
    return dict(row) if row else None

def revoke(connection,token):
    if token:connection.execute('DELETE FROM sessions WHERE token_hash=?',(hashlib.sha256(token.encode()).hexdigest(),))
