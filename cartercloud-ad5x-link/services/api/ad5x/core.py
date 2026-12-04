"""Persistent records and errors. One API process owns the printer operation lock."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class Fault(Exception):
    def __init__(self, code, message, status=409):
        self.code, self.message, self.status = code, message, status


def digest(value):
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def uid():
    return uuid.uuid4().hex


class Store:
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / 'blobs').mkdir(exist_ok=True)
        self.path = self.root / 'link.sqlite3'
        with self.db() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY, applied REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS records(kind TEXT, id TEXT, data TEXT NOT NULL, PRIMARY KEY(kind,id));
            CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, name TEXT, scopes TEXT, expires REAL, revoked INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS starts(key TEXT PRIMARY KEY, job TEXT NOT NULL, fingerprint TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS operations(printer TEXT PRIMARY KEY, owner TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at REAL, event TEXT, job TEXT, detail TEXT);
            ''')
            db.execute('INSERT OR IGNORE INTO migrations VALUES(1,?)', (time.time(),))
            # A restart never repeats an upload or a physical action.
            for ident, raw in db.execute("SELECT id,data FROM records WHERE kind='job'").fetchall():
                job = json.loads(raw)
                if job['state'] in ['STARTING', 'UPLOADING', 'SLICING', 'PREFLIGHT']:
                    job['state'] = 'START_UNKNOWN' if job['state'] == 'STARTING' else 'INTERRUPTED'
                    job['error'] = 'Service restarted. Inspect printer state before preparing again.'
                    db.execute("UPDATE records SET data=? WHERE kind='job' AND id=?", (json.dumps(job), ident))
            db.execute('DELETE FROM operations')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def put(self, kind, item):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)', (kind, item['id'], json.dumps(item)))
        return item

    def get(self, kind, ident):
        with self.db() as db:
            row = db.execute('SELECT data FROM records WHERE kind=? AND id=?', (kind, ident)).fetchone()
        if not row:
            raise Fault('not_found', 'This item is unavailable.', 404)
        return json.loads(row[0])

    def all(self, kind):
        with self.db() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT data FROM records WHERE kind=? ORDER BY rowid DESC', (kind,))]

    def blob(self, content):
        sha = digest(content)
        path = self.root / 'blobs' / sha
        if not path.exists():
            temp = path.with_suffix('.' + uid())
            temp.write_bytes(content)
            temp.replace(path)
        return sha

    def read(self, sha):
        if len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha):
            raise Fault('invalid_hash', 'Invalid artifact identifier.', 400)
        return (self.root / 'blobs' / sha).read_bytes()

    def event(self, event, job=None, detail=None):
        with self.db() as db:
            db.execute('INSERT INTO audit(at,event,job,detail) VALUES(?,?,?,?)', (time.time(), event, job, json.dumps(detail or {})))
