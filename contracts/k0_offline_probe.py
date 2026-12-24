"""K0-only reproducible diagnostic of source code. Never import live app.py.
Runs in temp DB, rebuilds semantic.py only in a temporary copy, no network.
No assertion that subsequent repaired implementations must fail these probes.
"""
import ast, gzip, hashlib, importlib.util, json, os, shutil, sqlite3, subprocess, sys, tempfile, time, types
from pathlib import Path

root = Path(__file__).resolve().parents[1]

def definitions(path):
    data = path.read_bytes()
    names = {n.name for n in ast.parse(data).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    return len(data), names

with tempfile.TemporaryDirectory() as tmp:
    dst = Path(tmp)
    model = dst / 'research/model-eval'
    model.mkdir(parents=True)
    shutil.copy2(root / 'semantic.py', dst / 'semantic.py')
    for name in ('build_runtime.py', 'editorial_policy.py', 'model_budget_ledger.py', 'editorial_worker.py'):
        shutil.copy2(root / 'research/model-eval' / name, model / name)
    before_size, before = definitions(dst / 'semantic.py')
    subprocess.run([sys.executable, str(model / 'build_runtime.py')], check=True)
    after_size, after = definitions(dst / 'semantic.py')
    print('Builder:', before_size, '→', after_size, 'bytes;', len(before), '→', len(after), 'top-level definitions')
    print('Lost:', ', '.join(sorted(before - after)) or 'none')

# No inference backend and no app import. This is a fresh temporary SQLite fixture.
sys.modules['semantic'] = types.SimpleNamespace(vectors=lambda rows, db: {})
spec = importlib.util.spec_from_file_location('radar_probe', root / 'radar.py')
radar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(radar)
with tempfile.TemporaryDirectory() as tmp:
    def db(): return sqlite3.connect(Path(tmp) / 'fixture.sqlite')
    now = int(time.time())
    with db() as c:
        c.executescript('CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER); CREATE TABLE attachments(chat INTEGER,id INTEGER,path TEXT); CREATE TABLE image_ocr(path TEXT,text TEXT); CREATE TABLE message_lifecycle(chat INTEGER,id INTEGER,deleted INTEGER);')
        for i in range(10):
            c.execute('INSERT INTO messages VALUES(?,?,?,?,0)', (100 + i, i + 1, now - 60 - i, 'Вход на Drake не работает'))
        c.execute('INSERT INTO messages VALUES(?,?,?,?,0)', (100, 11, now, 'Администрация сообщила о блокировке на сервере Drake после жалобы.'))
    print('Short signal score:', radar.classify('Вход на Drake не работает', 0))
    radar.run(db, lambda c: set(range(100, 110)), ['Drake'])
    with db() as c:
        print('Classified:', c.execute('SELECT count(*) FROM radar').fetchone()[0])
        print('Groups:', c.execute('SELECT score,channel_count,copy_count,summary FROM radar_events').fetchall())
    first = [(100, 1, now, 'Администрация сообщила о блокировке игрока на сервере Drake', 60, 'Сообщество')]
    second = (101, 2, now + 1, 'Администрация сообщила о блокировке игрока на сервере Drake после жалобы', 62, 'Сообщество')
    for rows in (first, [second, *first]):
        groups = radar.group_candidates(rows, {}, ['Drake'])
        lead = max(groups[0]['rows'], key=lambda r: r[4])
        print('Same-topic groups:', len(groups), 'derived key:', hashlib.sha256(str((lead[0], lead[1])).encode()).hexdigest()[:20])

# Execute isolated archive function definition extracted from inspected file,
# with a synthetic DB, no service data and no side-effectful module import.
module = ast.parse((root / 'app.py').read_text(encoding='utf-8'))
node = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == 'archive')
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    def db(): return sqlite3.connect(data / 'fixture.sqlite')
    ns = dict(gzip=gzip, json=json, time=time, os=os, TG_HOT_RETENTION_DAYS=3, DATA=data, db=db)
    exec(compile(ast.Module(body=[node], type_ignores=[]), 'archive extracted', 'exec'), ns)
    with db() as c:
        c.executescript('CREATE TABLE messages(chat,id,ts,text,media); CREATE TABLE message_lifecycle(chat,id,deleted,edit_ts); CREATE TABLE official_tg_reply_observations(peer,mid); CREATE TABLE media_jobs(chat,id); CREATE TABLE counters(name PRIMARY KEY,value);')
    (data / 'archive-old.jsonl.gz').write_bytes(gzip.compress(b'old-placeholder'))
    for i in range(2):
        with db() as c:
            c.execute('INSERT INTO messages VALUES(?,?,?,?,0)', (1, i, int(time.time()) - 4 * 86400, 'synthetic fixture'))
        ns['archive']()
        print('Archive cycle', i + 1, 'file count', len(list(data.glob('archive-*.jsonl.gz'))))
    with db() as c:
        print('Hot messages:', c.execute('SELECT count(*) FROM messages').fetchone()[0], 'archived:', c.execute("SELECT value FROM counters WHERE name='archived'").fetchone()[0])
    print('Original old archive remains:', (data / 'archive-old.jsonl.gz').exists())
