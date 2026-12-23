import os,re,shutil,subprocess,time,csv,io
from pathlib import Path
from collections import defaultdict
from PIL import Image,ImageOps
status='Ожидание OCR'
VERSION='v09'
def init(db):
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS image_ocr(path TEXT PRIMARY KEY,text TEXT NOT NULL,status TEXT NOT NULL,updated INTEGER NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS ocr_meta(version TEXT PRIMARY KEY)')
  if not c.execute('SELECT 1 FROM ocr_meta WHERE version=?',(VERSION,)).fetchone():
   tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
   for table in ('radar','embeddings','radar_events'):
    if table in tables:c.execute('DELETE FROM '+table)
   c.execute('DELETE FROM image_ocr')
   c.execute('INSERT INTO ocr_meta VALUES(?)',(VERSION,))
def clean(tsv):
 lines=defaultdict(list)
 for r in csv.DictReader(io.StringIO(tsv),delimiter='\t',quoting=csv.QUOTE_NONE):
  try:
   w=(r['text'] or '').strip(); conf=float(r['conf'])
   if conf<65 or not re.search(r'[А-Яа-яЁёA-Za-z0-9]',w):continue
   if len(w)<2 and w.lower() not in 'а и в к с у о я'.split():continue
   if not re.search(r'[А-Яа-яЁёA-Za-z]{2,}|\d{2,}',w) and len(w)>1:continue
   if re.search(r'[А-Яа-яЁё]',w) and re.search(r'[A-Za-z]',w):continue
   lines[tuple(r[k] for k in ('page_num','block_num','par_num','line_num'))].append((w,conf))
  except (ValueError,KeyError,TypeError):continue
 out=[]
 for words in lines.values():
  s=' '.join(w for w,_ in words); meaningful=re.findall(r'[А-Яа-яЁёA-Za-z]{3,}',s)
  if len(meaningful)<2 or len(s)<12 or sum(c for _,c in words)/len(words)<75:continue
  out.append(s)
 return '\n'.join(out)[:12000]
def run(db,media):
 global status
 if not shutil.which('tesseract'):status='Tesseract недоступен';return
 with db() as c:
  rows=c.execute("SELECT a.path FROM attachments a LEFT JOIN image_ocr o ON o.path=a.path WHERE a.kind='photo' AND a.path IS NOT NULL AND o.path IS NULL GROUP BY a.path LIMIT 4").fetchall()
 for (name,) in rows:
  if not re.fullmatch(r'[a-f0-9]{64}\.webp',name):continue
  path=Path(media)/name
  if not path.is_file():continue
  try:
   with Image.open(path) as im:
    im=ImageOps.autocontrast(im.convert('L'),cutoff=1); buf=io.BytesIO();im.save(buf,'PNG')
   p=subprocess.run(['tesseract','stdin','stdout','-l','rus+eng','--psm','11','tsv'],input=buf.getvalue(),capture_output=True,timeout=25,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
   if p.returncode:status='Ошибка Tesseract';return
   text=clean(p.stdout.decode('utf-8','replace')); state='ok' if text else 'low_quality'
  except subprocess.TimeoutExpired:text='';state='timeout'
  except (OSError,ValueError):text='';state='error'
  with db() as c:
   c.execute('INSERT OR IGNORE INTO image_ocr VALUES(?,?,?,?)',(name,text,state,int(time.time())))
   c.execute('DELETE FROM radar WHERE EXISTS (SELECT 1 FROM attachments a WHERE a.chat=radar.chat AND a.id=radar.id AND a.path=?)',(name,))
 with db() as c:
  c.execute('DELETE FROM image_ocr WHERE NOT EXISTS (SELECT 1 FROM attachments a WHERE a.path=image_ocr.path)')
  n,t=c.execute("SELECT count(*),coalesce(sum(status='ok'),0) FROM image_ocr").fetchone()
 status=f'{n} обработано, {t} прошли фильтр'
