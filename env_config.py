"""Load simple local .env settings without overriding the process environment."""
from pathlib import Path
import os


def load_local_env(path=None):
    env_file = Path(path) if path is not None else Path(__file__).resolve().parent / '.env'
    try:
        lines = env_file.read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        name, sep, value = line.partition('=')
        name = name.strip()
        if not sep or not name or not name.replace('_', '').isalnum():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(name, value)
