from http.server import ThreadingHTTPServer
from pathlib import Path
import os
from application import Handler, connect

if __name__=='__main__':
    root=Path(__file__).parent; db_path=os.getenv('SANDBOX_DB',str(root/'sandbox.sqlite3')); log_path=os.getenv('SANDBOX_LOG',str(root/'sandbox.jsonl'))
    connect(db_path).close()
    host=os.getenv('SANDBOX_HOST','127.0.0.1'); port=int(os.getenv('SANDBOX_PORT','8765'))
    print(f'Sandbox API listening at http://{host}:{port}',flush=True)
    ThreadingHTTPServer((host,port),Handler.create(db_path,log_path)).serve_forever()
