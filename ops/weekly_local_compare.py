#!/usr/bin/env python3
"""One-shot weekly owner audit of existing PUBLIC game observations.
No new provider calls, production DB writes, private chat export or raw DB.
Compares publication times separately from actual first-seen timestamps.
"""
import collections,contextlib,datetime,gzip,hashlib,json,math,os,pathlib,pwd,re,sqlite3,stat,time,sys
from audit_real_editorial_funnel import resolver,ro,sanitize,RISK,HANDLE,ROOT,APP_SHA,RADAR_SHA
START=1797575352
END=1798180152
BENCH=pathlib.Path('/home/arzpulse-deploy/weekly-public-benchmark-2026-12-25.json')
BENCH_SHA='f07bf55a23a534826d42b301ba71826bc4ab39eb4c7148b1404eff445784f5ca'
OUT=pathlib.Path('/home/arzpulse-deploy/weekly-benchmark-local-comparison-2026-12-25.json')
BENCH_HANDLES={'forumnick','arizonarphot'}
MAX_ARCHIVES=120
MAX_ARCHIVE_BYTES=64*1024*1024
MAX_PUBLIC_ROWS=15000
MAX_META_ROWS=20000
STOP=set('которые который которая этого будут может после снова новый вчера сегодня завтра игрок игроки игрока сервер сервера аризона arizona проект проекта почему какой как считаете теперь просто очень более форум форумник сообщение рублей миллиард млрд миллиарда вирт новость новости'.split())
URLS=re.compile(r'https://(?:t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}|forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/?)|(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|rutube\.ru/video/[a-f0-9]{32}/?|vk\.com/wall-[1-9][0-9]{0,19}_[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+)')
def sha(b):return hashlib.sha256(b).hexdigest()
def day(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat() if t else None
def canon(u):
 if not isinstance(u,str):return None
 if 'youtube.com/watch?v=' in u:return u.replace('www.youtube','youtube')
 if 'forum.arizona-rp.com' in u:return u.rstrip('/')+'/' if '/post-' not in u else u.rstrip('/')
 return u.rstrip('/')
def stamp(v):
 if not isinstance(v,str) or not v:return (None,'unknown')
 try:
  d=datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
  if d.tzinfo is not None:return int(d.timestamp()),'exact'
  if re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):return int(d.replace(tzinfo=datetime.timezone.utc).timestamp()),'day'
 except ValueError:pass
 return None,'unknown'
def words(v):
 if not isinstance(v,str):return set()
 return {x for x in re.findall(r'[^\W_]+(?:_[^\W_]+)*',v.casefold(),re.UNICODE) if (len(x)>=4 or x.isdigit() and len(x)>=2) and x not in STOP}
def root():
 raw=BENCH.read_bytes()
 if sha(raw)!=BENCH_SHA:raise ValueError('benchmark hash')
 b=json.loads(raw)
 if b.get('schema')!='public_editorial_benchmark_v1' or b.get('start_ts')!=START or b.get('end_ts')!=END:raise ValueError('benchmark window')
 now=int(time.time())
 handles,peer_for,_=resolver(ROOT/'app.py',ROOT/'radar.py',now)
 result={'method':'weekly_benchmark_local_v1','start_ts':START,'end_ts':END,'benchmark_sha256':BENCH_SHA,'source_snapshot_ts':now,'provider_requests':0,'production_writes':0,'publication_ready':False}
 observations={};lifecycle={};peer_map={};caps={};archive_count=0
 def addrow(r,where,seen_by=None):
  if not isinstance(r,(list,tuple)) or len(r)!=5:return
  p,i,t,body,m=r
  if type(p) is not int or p not in peer_map or type(i) is not int or i<=0 or type(t) is not int or not START<=t<=END:return
  if lifecycle.get((p,i),0)==1:return
  h=peer_map[p];url=f'https://t.me/{h}/{i}';key=(p,i)
  if len(observations)>=MAX_PUBLIC_ROWS and key not in observations:caps['public_rows']=True;return
  # Keep public excerpts short; no contacts, profile tracing, secrets or private messages.
  excerpt=sanitize(body,400) if isinstance(body,str) else None
  exact=[] if not excerpt else [canon(x) for x in URLS.findall(body)][:12]
  row=dict(url=url,channel=h,provider='telegram_public',published_ts=t,date_precision='exact',observed_by_ts=seen_by,retained_kind=where,excerpt=excerpt,explicit_links=exact)
  old=observations.get(key)
  if not old or where=='hot':observations[key]=row
  elif seen_by and (not old.get('observed_by_ts') or seen_by<old['observed_by_ts']):old['observed_by_ts']=seen_by
 with ro(ROOT/'data'/'pulse.db') as c:
  for h in handles(c,512):
   p=peer_for(c,h)
   if p is not None and HANDLE.fullmatch(h):peer_map.setdefault(p,h)
  if set(BENCH_HANDLES)-set(peer_map.values()):caps['benchmark_public_scope_missing']=True
  if not peer_map:raise ValueError('no approved public scope')
  marks=','.join('?' for _ in peer_map)
  for p,i,d in c.execute(f'SELECT chat,id,deleted FROM message_lifecycle WHERE chat IN ({marks})',tuple(peer_map)):lifecycle[(p,i)]=d
  for r in c.execute(f'SELECT chat,id,ts,text,media FROM messages WHERE chat IN ({marks}) AND ts BETWEEN ? AND ?',(*peer_map,START,END)):addrow(r,'hot')
  hot=len(observations)
  # Archived file modification time is a conservative retention timestamp, not exact ingestion.
  files=sorted((p for p in (ROOT/'data').glob('archive-*.jsonl.gz') if re.fullmatch(r'archive-[0-9]+\.jsonl\.gz',p.name)),key=lambda p:p.name)
  archive_bytes=0
  for p in files[:MAX_ARCHIVES]:
   try:
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_ARCHIVE_BYTES:continue
    seen_by=int(st.st_mtime)
    if seen_by<START:continue
    with gzip.open(p,'rb') as f:
     while True:
      one=f.readline(100001)
      if not one:break
      archive_bytes+=len(one)
      if len(one)>100000 or archive_bytes>MAX_ARCHIVE_BYTES:caps['archive_bytes']=True;break
      try:addrow(json.loads(one),'archive',seen_by)
      except (ValueError,TypeError):continue
    archive_count+=1
    if caps.get('archive_bytes'):break
   except (OSError,ValueError):caps['archive_read_error']=True
  if len(files)>MAX_ARCHIVES:caps['archive_count']=True
  ext=[]
  def meta(db,table,label):
   if table not in ('external_entries',):raise ValueError('table')
   for provider,rid,title,url,source_date,first,last in db.execute(f'SELECT provider,remote_id,title,url,published_label,first_seen,last_seen FROM {table} ORDER BY last_seen DESC LIMIT ?',(MAX_META_ROWS+1,)):
    if len(ext)>=MAX_META_ROWS:caps['metadata_rows']=True;break
    if provider not in ('forum_thread','forum_result','forum_candidate','official_help','youtube','rutube','vk','arzhub_changes'):continue
    if provider=='arzhub_changes':continue # not an identity/ownership graph; metadata only omitted here
    if not isinstance(url,str) or not URLS.fullmatch(url):continue
    t,precision=stamp(source_date)
    if t is not None and t<START and (type(last) is not int or last<START):continue
    if type(first) is not int or first>END:continue # no future observation when matching
    title=sanitize(title,200)
    if not title:continue
    ext.append(dict(provider=provider,url=canon(url),published_ts=t,date_precision=precision,observed_by_ts=first,excerpt=title,retained_kind='external_metadata',explicit_links=[]))
  meta(c,'external_entries','pulse')
  with ro(ROOT/'data'/'youtube-cache.db') as y:meta(y,'external_entries','yt')
 dedup={}
 for x in ext:
  k=(x['provider'],x['url'])
  if k not in dedup or x['observed_by_ts']<dedup[k]['observed_by_ts']:dedup[k]=x
 ext=list(dedup.values())
 tg=list(observations.values());counts=collections.Counter(x['channel'] for x in tg)
 candidates=[x for x in tg if x['channel'] not in BENCH_HANDLES and x['excerpt']]+ext
 by_url={canon(x['url']):x for x in tg+ext}
 benchmark=[dict(p,channel=h) for h,ch in b['channels'].items() for p in ch['posts']]
 toks=[words(x['excerpt']) for x in candidates];freq=collections.Counter(w for wset in toks for w in wset)
 def scored(target):
  q=words(target.get('excerpt'));pt=target['published_ts'];explicit={canon(x) for x in target.get('source_refs',[])}
  exact=[];ranked=[]
  for i,x in enumerate(candidates):
   pub=x.get('published_ts');obs=x.get('observed_by_ts');precision=x.get('date_precision')
   before_pub=pub is not None and (pub<pt if precision=='exact' else pub+86400<=pt if precision=='day' else False)
   before_obs=type(obs) is int and obs<pt
   match=canon(x['url']) in explicit
   same_ref=canon(target['url']) in x.get('explicit_links',[])
   if same_ref:continue # citation to benchmark is downstream or circular
   if not before_pub and not before_obs and not match:continue
   overlap=q&toks[i];score=sum(math.log(1+(len(candidates)+1)/(1+freq[w])) for w in overlap)
   if not match and (len(overlap)<2 or score<4):continue
   item=dict(source_url=x['url'],provider=x['provider'],published_ts=pub,date_precision=precision,observed_by_ts=obs,published_before_benchmark=before_pub,observed_before_benchmark=before_obs,retained_kind=x['retained_kind'],excerpt=x['excerpt'],shared_terms=sorted(overlap)[:8],match_method='exact_citation' if match else 'lexical_candidate',not_verified=True)
   if match:exact.append(item)
   else:ranked.append((score,x['url'],item))
  ranked.sort(key=lambda a:(-a[0],a[1]))
  # Source diversity: do not crowd the result with 20 on one platform.
  result=[];counter=collections.Counter()
  for _,_,x in ranked:
   bucket=x['provider']
   if counter[bucket]>=3:continue
   result.append(x);counter[bucket]+=1
   if len(result)>=8:break
  own=by_url.get(canon(target['url']));missing=sorted(explicit-{canon(x['source_url']) for x in exact})
  self_context=[dict(url=u,retained=u in by_url) for u in missing if any(u.startswith('https://t.me/'+h+'/') for h in BENCH_HANDLES)]
  return dict(benchmark_url=target['url'],published_ts=pt,channel=target['channel'],excerpt=target.get('excerpt'),views_approx=target.get('views_approx'),reaction_total_approx=target.get('reaction_total_approx'),comments_approx=target.get('comments_approx'),explicit_source_refs=sorted(explicit),own_collected=bool(own),own_retained_kind=own['retained_kind'] if own else None,own_observed_by_ts=own.get('observed_by_ts') if own else None,exact_nonbenchmark_citations=exact,self_context=self_context,explicit_unmatched_refs=missing,lexical_candidates=result,publication_ready=False)
 cases=[scored(x) for x in benchmark]
 result.update(public_peers=len(peer_map),hot_public_rows=hot,archived_public_unique_extra=len(tg)-hot,archive_files_checked=archive_count,archive_decompressed_bytes=archive_bytes,caps=caps,public_rows_by_channel=dict(counts),external_metadata_by_provider=dict(collections.Counter(x['provider'] for x in ext)),benchmark_total=len(cases),benchmark_retained=sum(x['own_collected'] for x in cases),exact_nonbenchmark=sum(bool(x['exact_nonbenchmark_citations']) for x in cases),any_lexical=sum(bool(x['lexical_candidates']) for x in cases),any_observed_before_candidate=sum(any(y['observed_before_benchmark'] for y in x['lexical_candidates']+x['exact_nonbenchmark_citations']) for x in cases),cases=cases)
 data=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
 fd=os.open(OUT,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
 user=pwd.getpwnam('arzpulse-deploy')
 with os.fdopen(fd,'wb') as f:
  os.fchown(f.fileno(),user.pw_uid,user.pw_gid);f.write(data);f.flush();os.fsync(f.fileno())
 print(json.dumps({'result':'WEEKLY_LOCAL_COMPARISON','sha256':sha(data),'bytes':len(data),**{k:v for k,v in result.items() if k not in ('cases','public_rows_by_channel')}},ensure_ascii=False))
if __name__=='__main__':
 try:root()
 except Exception as e:print(json.dumps({'result':'STOP','error_class':type(e).__name__,'reason':str(e)[:120] if isinstance(e,ValueError) else None}));sys.exit(1)
