# Run from repo root: python3 research/tests/replay_message_lifecycle.py
# Synthetic fixtures only; no app startup, Telegram connection, real database, or AI API.
import os, ast, asyncio, sqlite3, time, tempfile, gzip, json, pathlib, types, sys, hashlib, datetime, shutil
from PIL import Image
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path.cwd()))
sys.modules['semantic']=types.SimpleNamespace(vectors=lambda rows,db:{})
import radar, ocr
tree=ast.parse(pathlib.Path('app.py').read_text())
main=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='main')
parts=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ['archive','media_kind','encode_image']]
parts += [n for n in main.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='store']
tmp=tempfile.TemporaryDirectory(); DATA=pathlib.Path(tmp.name); MEDIA=DATA/'media';MEDIA.mkdir()
def db():return sqlite3.connect(DATA/'pulse.db')
env=dict(globals(),capacity=lambda:True, client=None)
exec(compile(ast.Module(body=parts,type_ignores=[]),'app.py','exec'),env)
with db() as c:
 c.executescript('CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));CREATE TABLE seen(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id));CREATE TABLE sources(peer INTEGER);INSERT INTO sources VALUES(101);INSERT INTO sources VALUES(102);CREATE TABLE attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT,PRIMARY KEY(chat,id));CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER);')
ocr.init(db)
def msg(mid,text,date=None):return types.SimpleNamespace(id=mid,raw_text=text,date=date or datetime.datetime.now(datetime.timezone.utc),sticker=False,gif=False,photo=False,document=None,video=False,media=None)
def q(sql,args=()):
 with db() as c:return c.execute(sql,args).fetchall()
def store(chat,m):return asyncio.run(env['store'](chat,m))
assert store(101,msg(1,'Обновление рынка: новый патч, цены изменены; крафт предметов и экономика сервера'))
radar.run(db)
before=q('SELECT key,summary FROM radar_events')
assert store(101,msg(1,'Исправление: опубликованные сведения не соответствуют действительности'))
after=q('SELECT text FROM messages WHERE chat=101 AND id=1')
print('EDIT',after,'event before',before)
assert after[0][0].startswith('Обновление')
# test stable event key with stronger lead
assert store(102,msg(2,'Обновление рынка: новый патч, цены изменены; крафт предметов и экономика сервера. Баг, сбой, админ.'))
radar.run(db)
print('LEAD',before,q('SELECT key,summary,members FROM radar_events'))
# archive with attachment + OCR
old=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=4)
assert store(101,msg(77,'старый тестовый текст',old))
image=MEDIA/('a'*64+'.webp');Image.new('RGB',(32,32),'white').save(image)
with db() as c:
 c.execute('INSERT INTO attachments VALUES(101,77,"photo",?)',(image.name,))
 c.execute('INSERT INTO image_ocr VALUES(?, "старый OCR", "ok", 1)',(image.name,))
env['archive']()
print('ARCHIVE',q('SELECT count(*) FROM messages WHERE id=77'),q('SELECT count(*) FROM attachments WHERE id=77'),q('SELECT count(*) FROM image_ocr WHERE path=?',(image.name,)),q('SELECT count(*) FROM seen WHERE id=77'),image.exists(),len(list(DATA.glob('archive-*.jsonl.gz'))))
assert not q('SELECT * FROM messages WHERE id=77') and q('SELECT * FROM attachments WHERE id=77')
assert store(101,msg(77,'старый текст после коррекции',old))
print('REPLAY AFTER ARCHIVE',q('SELECT count(*) FROM messages WHERE id=77'))
# real OCR.run with stubbed subprocess output, actual image and real DB
assert store(101,msg(99,'Скриншот'))
image2=MEDIA/('b'*64+'.webp');Image.new('RGB',(32,32),'white').save(image2)
with db() as c:
 c.execute('UPDATE messages SET media=1 WHERE chat=101 AND id=99')
 c.execute('INSERT INTO attachments VALUES(101,99,"photo",?)',(image2.name,))
radar.run(db)
before_ocr=q('SELECT score FROM radar WHERE id=99')
tsv='page_num\tblock_num\tpar_num\tline_num\tconf\ttext\n'+'\n'.join('1\t1\t1\t1\t95\t'+w for w in 'Обновление рынка цен новый патч сбой админ подтвердил баг'.split())+'\n'
with patch.object(ocr.shutil,'which',return_value='tesseract'),patch.object(ocr.subprocess,'run',return_value=types.SimpleNamespace(returncode=0,stdout=tsv.encode())):ocr.run(db,MEDIA)
print('OCR invalidated',before_ocr,q('SELECT score FROM radar WHERE id=99'),q('SELECT text FROM image_ocr WHERE path=?',(image2.name,)))
radar.run(db)
print('OCR recomputed',q('SELECT score FROM radar WHERE id=99'))
assert q('SELECT score FROM radar WHERE id=99')[0][0]>before_ocr[0][0]
print('EVENT HANDLERS', [ast.unparse(x) for n in ast.walk(main) if isinstance(n,ast.AsyncFunctionDef) for x in n.decorator_list])
# current refresh SQL does not retry previously marked NULL paths.
assert store(101,msg(100,'вложение с ошибкой'))
with db() as c:
 c.execute('UPDATE messages SET media=1 WHERE chat=101 AND id=100')
sql=next(n.value for n in ast.walk(main) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('SELECT m.id FROM messages m LEFT JOIN attachments'))
print('MISSING MEDIA before placeholder',q(sql,(101,)))
with db() as c:c.execute('INSERT INTO attachments VALUES(101,100,"photo",NULL)')
print('MISSING MEDIA after placeholder',q(sql,(101,)))
assert (100,) not in q(sql,(101,))
