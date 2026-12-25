#!/usr/bin/env python3
"""Owner one-time, <=40 matched old public posts, no live DB writes, no raw export."""
import ast,collections,contextlib,datetime,hashlib,html.parser,json,os,pathlib,pwd,re,sqlite3,stat,time,urllib.request,urllib.error,urllib.parse
ROOT=pathlib.Path('/opt/arzpulse');BACKUP=pathlib.Path('/var/backups/arzpulse-deploy/forum-v8-pilot-w7zpcevv')
APP_SHA='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
WINDOW_END=1798174292;MAX=40;BASE='https://arizona-ai.ru/api/v1/forum/post/';ID=re.compile(r'[1-9][0-9]{0,19}')
DISPOSITION={'complaint_partial','complaint_accepted','complaint_rejected','sanction_upheld','sanction_revoked','sanction_changed'}
def sha(v):return hashlib.sha256(v.encode()).hexdigest()
def stamp(v):
 if type(v) is int:return v
 if isinstance(v,str) and re.fullmatch(r'[1-9][0-9]{0,9}',v):return int(v)
 if isinstance(v,str) and 'T' in v:
  try:
   d=datetime.datetime.fromisoformat(v.replace('Z','+00:00'));return int(d.timestamp()) if d.tzinfo else None
  except (ValueError,OverflowError):pass
 return None
def module(app):
 raw=app.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=APP_SHA:raise ValueError('app_sha')
 wanted={'_forum_v8_embedded','forum_visible_body','forum_listing_closed'}
 nodes=[n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name in wanted]
 if len(nodes)!=3:raise ValueError('app_subset')
 scope={'html':html};exec(compile(ast.Module(body=nodes,type_ignores=[]),'verified_subset','exec'),scope)
 return scope['_forum_v8_embedded']()[0],scope['forum_visible_body'],scope['forum_listing_closed']
def query(c,exact=None):
 where="" if exact is None else " AND o.thread_id=? AND o.post_id=? AND o.token=?"
 return c.execute("""SELECT o.thread_id,o.post_id,o.source_revision,o.source_date,o.token,o.text_hash,o.visible_hash,e.flags,
 EXISTS(SELECT 1 FROM knowledge_forum_facts f WHERE f.token=o.token AND (kind='outcome_phrase_mentioned' OR (kind='administrative_statement_mentioned' AND value IN ('penalty_correct','penalty_error','penalty_removed','partial'))))
 FROM knowledge_forum_observations o JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
 JOIN forum_details d ON d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 WHERE o.provider='forum_thread' AND o.role='reply_statement' AND o.shape='both' AND o.observed BETWEEN ? AND ?
 AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=o.provider AND r.remote_id=o.thread_id)
 AND NOT EXISTS(SELECT 1 FROM forum_listing_versions v WHERE v.thread_id=o.thread_id AND v.pending_since>0)
 AND o.id=(SELECT max(j.id) FROM knowledge_forum_observations j WHERE j.provider=o.provider AND j.thread_id=o.thread_id AND j.post_id=o.post_id AND j.source_revision=o.source_revision AND j.role=o.role)
 """+where+" ORDER BY o.observed DESC,o.id DESC LIMIT 513",(WINDOW_END-86400,WINDOW_END)+(() if exact is None else (exact[0],exact[1],exact[4]))).fetchall()
def eligible(row,closed):
 t,p,rev,date,token,h1,h2,flags,legacy=row
 return all(isinstance(x,str) and ID.fullmatch(x) for x in (t,p)) and closed(flags) and stamp(date) is not None and WINDOW_END-7*86400<=stamp(date)<=WINDOW_END and all(isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h) for h in (token,h1,h2))
def select(c,closed):
 rows=query(c);by={};seen=set()
 for r in rows[:512]:
  if not eligible(r,closed) or r[1] in seen:continue
  seen.add(r[1]);by.setdefault(r[0],collections.deque()).append(r)
 picks=[]
 while by and len(picks)<MAX:
  for tid in list(by):
   picks.append(by[tid].popleft())
   if not by[tid]:del by[tid]
   if len(picks)>=MAX:break
 return picks,len(seen),len(rows)>512
def evaluate(row,obj,compare,visible_body):
 tid,pid,rev,date,token,h1,h2,flags,legacy=row
 if not isinstance(obj,dict) or obj.get('status')!='success' or not isinstance(obj.get('data'),dict):return 'schema',None
 d=obj['data'];thread=d.get('thread')
 if str(d.get('id'))!=pid or not isinstance(thread,dict) or str(thread.get('id'))!=tid:return 'identity',None
 try:u=urllib.parse.urlsplit(d.get('url',''))
 except (TypeError,ValueError):return 'identity',None
 if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or u.query or u.fragment or u.path.rstrip('/') not in ('/threads/'+tid+'/post-'+pid,'/posts/'+pid):return 'identity',None
 if thread.get('is_closed') is not True:return 'state_changed',None
 if stamp(d.get('create_date'))!=stamp(date):return 'date_changed',None
 raw=d.get('text_content');vis,_=visible_body(d.get('html_content'),max_visible=64000)
 if not isinstance(raw,str) or not raw.strip() or len(raw)>64000 or not isinstance(vis,str) or not vis.strip():return 'representation_missing',None
 if (sha(raw),sha(vis))!=(h1,h2):return 'content_changed',None
 b=compare(raw,vis,'reply_statement')
 cand=not b['conflict'] and not b['correction_context'] and any(x['kind']=='candidate_clause' and x['value'] in DISPOSITION for x in b['candidates'])
 return 'paired',dict(v8_any=bool(b['candidates']),v8_disposition=bool(cand),legacy_disposition=bool(legacy),v8_only_disposition=bool(cand and not legacy),legacy_only_disposition=bool(legacy and not cand),both_disposition=bool(legacy and cand),neither_disposition=bool(not legacy and not cand),conflict=bool(b['conflict']),correction=bool(b['correction_context']),disagreement=bool(b['raw_only'] or b['visible_only']))
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
def get(pid,key):
 if not ID.fullmatch(pid):return 'identity',None
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(urllib.request.Request(BASE+pid,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'ARZPulse/0.1 bounded matched replay'}),timeout=20) as r:
   raw=r.read(1024*1024+1)
   if len(raw)>1024*1024:return 'oversize',None
   return 'ok',json.loads(raw)
 except urllib.error.HTTPError as e:return 'rate_limit' if e.code==429 else 'auth' if e.code in (401,403) else 'http_error',None
 except (TimeoutError,OSError,ValueError,UnicodeError):return 'network_or_schema',None
def ro(path,immutable=False):
 return contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro'+('&immutable=1' if immutable else ''),uri=True,timeout=.5))
def wait_slot(row,deadline):
 # Observe existing cooldown and recent reservations, no writes or override.
 # Separate conservative cadence; cannot atomically reserve under read-only rule.
 for _ in range(13):
  now=int(time.time())
  if now>=deadline:return 'time_limit'
  with ro(ROOT/'data'/'pulse.db') as c:
   c.execute('PRAGMA query_only=ON')
   if query(c,row)!=[row]:return 'stale_revision'
   cooldown=c.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]
   if cooldown>now:return 'provider_cooldown'
   last=c.execute('SELECT max(ts) FROM forum_calls').fetchone()[0] or 0
  if now-last>=15:return 'ok'
  time.sleep(5)
 return 'no_idle_slot'
def run(backup,emit,key,compare,vis,closed):
 with ro(backup/'pulse.db',True) as c:picks,n,truncated=select(c,closed)
 counts=collections.Counter();requests=0;deadline=int(time.time())+45*60
 def report(state):
  emit(dict(method='forum_matched_replay_v1',state=state,window_hours=24,window_end=WINDOW_END,eligible=n,truncated=truncated,selected=len(picks),requests=requests,totals=dict(counts),live_database_writes=0,model_calls=0,authority_verified=False,publication_ready=False))
 report('started')
 for row in picks:
  if requests:time.sleep(60)
  status=wait_slot(row,deadline)
  if status!='ok':
   counts[status]+=1
   if status=='stale_revision':continue
   break
  requests+=1 # increment before every attempted HTTP
  status,obj=get(row[1],key)
  if status!='ok':counts[status]+=1;report('stopped_on_http');break
  with ro(ROOT/'data'/'pulse.db') as c:
   if query(c,row)!=[row]:counts['stale_after_request']+=1;continue
  status,metrics=evaluate(row,obj,compare,vis);counts[status]+=1
  if metrics:
   for k,v in metrics.items():counts[k]+=int(v)
  del obj
  report('running')
 report('finished')
def main():
 if os.geteuid()!=0:raise SystemExit('root operator only, existing owner backup')
 if BACKUP.is_symlink() or BACKUP.stat().st_uid!=0 or stat.S_IMODE(BACKUP.stat().st_mode)&0o077:raise SystemExit('unsafe backup')
 # Once-only claim; never retry automatically after a partial run.
 marker=BACKUP/'matched-retro-24h.once'
 fd=os.open(marker,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600);os.close(fd)
 keyfile=ROOT/'data'/'forum-api.key';st=keyfile.lstat()
 if not stat.S_ISREG(st.st_mode) or st.st_uid!=pwd.getpwnam('arzpulse').pw_uid or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:raise SystemExit('key_unavailable')
 key=keyfile.read_text().strip()
 if not re.fullmatch('[A-Za-z0-9_-]{20,128}',key):raise SystemExit('key_invalid')
 compare,vis,closed=module(ROOT/'app.py')
 # Aggregate-only log for the existing restricted deploy user. Exclusive
 # creation, no following symlinks, no raw bodies, no ids/hashes in output.
 path=pathlib.Path('/home/arzpulse-deploy/forum-v8-matched-retro-2026-12-25.jsonl')
 fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600)
 p=pwd.getpwnam('arzpulse-deploy');os.fchown(fd,p.pw_uid,p.pw_gid)
 with os.fdopen(fd,'w',buffering=1) as f:
  def emit(x):
   line=json.dumps(x,ensure_ascii=False,sort_keys=True);f.write(line+'\n');f.flush();print(line,flush=True)
  try:run(BACKUP,emit,key,compare,vis,closed)
  except Exception as e:emit(dict(method='forum_matched_replay_v1',state='stopped_internal',error=type(e).__name__,publication_ready=False))
if __name__=='__main__':main()
