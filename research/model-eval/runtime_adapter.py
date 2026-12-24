# ARZ Pulse service adapter: canonical source copied into app.py by patch script.
# Only opaque preview packets leave the server. Disabled unless two explicit,
# owner-only operator files are supplied; GET routes never trigger paid calls.
MODEL_DB_NAME='editorial-model.sqlite'
MODEL_MARKER_NAME='editorial-model.enabled'
MODEL_KEY_NAME='openrouter-api.key'
_model_state_lock=threading.Lock()
_model_state={'phase':'disabled','last_cycle':0,'counts':{},'budget':None}

def _model_text(path,max_bytes):
 # Refuse symlinks, pipes, foreign owners and group/world-accessible files.
 try:
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 except OSError:return None
 try:
  st=os.fstat(fd)
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o077 or not 1<=st.st_size<=max_bytes:return None
  with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(max_bytes+1)
  if len(raw)>max_bytes:return None
  return raw.decode('ascii').strip()
 except (OSError,UnicodeError):return None
 finally:os.close(fd)

def editorial_model_config():
 marker=_model_text(DATA/MODEL_MARKER_NAME,64)
 if marker!='enabled-v1':return 'disabled',None
 key=_model_text(DATA/MODEL_KEY_NAME,256)
 if not key or not re.fullmatch(r'sk-or-v1-[A-Za-z0-9_-]{20,220}',key):return 'key_missing_or_invalid',None
 return 'configured',key

def _model_db_valid(create=False):
 path=DATA/MODEL_DB_NAME
 flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
 try:fd=os.open(path,flags)
 except FileNotFoundError:
  if not create:return False
  try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600)
  except OSError:return False
 except OSError:return False
 try:
  st=os.fstat(fd)
  return stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o077
 finally:os.close(fd)

def _model_status(phase,counts=None,budget=None):
 with _model_state_lock:
  _model_state.update(phase=phase,last_cycle=int(time.time()),counts=counts or {})
  if budget is not None:_model_state['budget']=budget

def editorial_model_runtime_state():
 phase,_=editorial_model_config()
 with _model_state_lock:val=dict(_model_state)
 val['configuration']=phase
 return val

def editorial_model_current(event_id,now=None):
 official=_model_official_id(event_id)
 if not official and not editorial_event_id_valid(event_id):return None
 now=int(time.time()) if now is None else now
 try:
  with db() as c:
   c.execute('BEGIN')
   if official:return _model_official_current(c,event_id,now)
   row=c.execute('SELECT revision FROM editorial_events WHERE event_id=?',(event_id,)).fetchone()
   if not row:return None
   preview=editorial_model_preview_read(c,event_id,row[0],now)
   if preview['status']!='preview_only':return None
   result=dict(local_event_id=event_id,revision=row[0],payload=preview['payload'])
   if semantic.canonical(result)!=preview['payload_sha256']:return None
   return result
 except (KeyError,ValueError,RuntimeError,sqlite3.Error):return None

def editorial_model_paid_candidate(packet):
 # Coarse metadata cannot resolve an unproven complaint or a source conflict.
 # Keep that review local instead of spending on generic actions / topic=none.
 if not isinstance(packet,dict) or not isinstance(packet.get('payload'),dict):return False
 p=packet['payload'];topics=p.get('topics',[])
 if not topics or p.get('gate_reason')!='ready' or p.get('verification') in ('conflict','unavailable'):return False
 if 'announcement' in p:return semantic.announcement_model_needed(p)
 if p.get('kind') not in ('auction','complaint','official_update'):return False
 # A current, dated source and meaningful topic are the minimum for expensive
 # triage; local checking still applies to apparent outcomes and allegations.
 types={'auction':('forum_result',),'complaint':('forum_reply_reference',),'official_update':('official_help',)}[p['kind']]
 return any(x.get('type') in types and x.get('date_precision') in ('exact','day') for x in p.get('sources',[]) if isinstance(x,dict))

def editorial_model_candidates(now=None,limit=4,ledger=False,verify_now=True):
 # Single pre-ranking query, maximum 48 source-bound previews; single-event
 # CTE for each preview. Never load all event bodies or use collection time.
 if type(limit) is not int or not 1<=limit<=12:raise ValueError('model candidate cap')
 now=int(time.time()) if now is None else now
 with db() as c:
  if ledger:
   if not _model_db_valid():return []
   c.execute('ATTACH DATABASE ? AS model_local',(str(DATA/MODEL_DB_NAME),))
   external_yt_attach(c)
  editorial_basis_register(c,now)
  prior=""
  pending="0"
  if ledger:
   pending="""EXISTS(SELECT 1 FROM model_local.suggestions j WHERE j.event_id=e.event_id AND j.revision=e.revision AND j.stage='cheap'
   AND (json_extract(j.suggestion,'$.priority')='high' OR e.verification='conflict'))
   AND NOT EXISTS(SELECT 1 FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='verify')"""
   if not verify_now:pending="0"
   # A newly evidenced video may merit one bounded re-review for the same
   # event revision. The exact payload digest is tested below before queuing.
   video_new="""e.event_id LIKE 'forum:%' AND
    (SELECT count(*) FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='cheap')<2
    AND EXISTS(SELECT 1 FROM yt.youtube_forum_citations f JOIN yt.youtube_description_check d
      ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
      WHERE f.thread_id=substr(e.event_id,7) AND f.checked>=?)"""
   prior=""" AND (NOT EXISTS(SELECT 1 FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='cheap') OR ("""+pending+") OR ("+video_new+"))"
  ready_only=' AND ('+EDITORIAL_CONCRETE+')' if ledger else ''
  primary="""EXISTS(SELECT 1 FROM forum_primary_observation o WHERE e.event_id='forum:'||o.thread_id
   AND o.body_shape='both' AND json_valid(o.topics) AND o.topics<>'[]' AND editorial_basis_stamp(o.source_date,'complaint')>=?)"""
  sql=EDITORIAL_SOURCE_CTE+""" SELECT e.event_id,e.revision FROM editorial_events e
   LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id
   WHERE e.verification<>'unavailable' AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
   AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
   AND NOT ("""+EDITORIAL_STALE+""")
   AND (coalesce(m.source_ts,0)>=? OR """+primary+""")
   AND (e.verification IN ('reply_available','same_post_agreement','conflict','official_reference') OR """+primary+""")"""+prior+ready_only+"""
   ORDER BY CASE WHEN ("""+pending+""") THEN 0 WHEN e.verification='conflict' THEN 1 WHEN ("""+EDITORIAL_CONCRETE+""") THEN 2 ELSE 3 END,
   coalesce(m.source_ts,0) DESC,e.updated DESC,e.event_id LIMIT 48"""
  c.execute('BEGIN')
  cutoff=now-7*86400
  params=(cutoff,cutoff,cutoff,now-EXT_YT_TTL) if ledger else (cutoff,cutoff,cutoff)
  selected=c.execute(sql,params).fetchall()
  out=_model_official_candidates(c,now,min(2,limit),ledger,verify_now)
  if len(out)>=limit:return out
  for eid,rev in selected:
   try:
    view=editorial_model_preview_read(c,eid,rev,now)
    if view['status']!='preview_only':continue
    packet=dict(local_event_id=eid,revision=rev,payload=view['payload'])
    digest=semantic.canonical(packet)
    if digest!=view['payload_sha256']:continue
    if ledger:
     if not editorial_model_paid_candidate(packet):continue
     args=(eid,rev,digest)
     prior_cheap=c.execute("SELECT count(*) FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='cheap'",(eid,rev)).fetchone()[0]
     exact=c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND payload_sha=? AND stage='cheap'",args).fetchone()
     if exact:
      stage=c.execute("SELECT 1 FROM model_local.suggestions WHERE event_id=? AND revision=? AND payload_sha=? AND stage='cheap' AND (json_extract(suggestion,'$.priority')='high' OR ?='conflict')",(*args,packet['payload']['gate_reason'])).fetchone()
      if not verify_now or not stage or c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND payload_sha=? AND stage='verify'",args).fetchone():continue
     elif prior_cheap and (prior_cheap>=2 or not packet['payload']['has_video_pointer']):continue
    out.append(packet)
    if len(out)>=limit:break
   except (ValueError,RuntimeError,KeyError):continue
  return out

def editorial_model_tick(stop=None,transport_factory=None):
 phase,key=editorial_model_config()
 if phase!='configured':
  _model_status(phase);return {}
 if stop and stop.is_set():return {}
 if not heavy_ok() or shutil.disk_usage(DATA).free<8*1024**3:
  _model_status('paused_resources');return {}
 if not _model_db_valid(create=True):
  _model_status('database_unavailable');return {}
 try:
  ledger=semantic.Ledger(DATA/MODEL_DB_NAME);results=semantic.ResultStore(DATA/MODEL_DB_NAME)
  def current(eid):
   if stop and stop.is_set():return None
   state,new_key=editorial_model_config()
   if state!='configured' or not hmac.compare_digest(key,new_key) or not heavy_ok():return None
   p=editorial_model_current(eid)
   return p if editorial_model_paid_candidate(p) else None
  transport=(transport_factory or semantic.OpenRouter)(key)
  worker=semantic.Worker(ledger,results,current,transport)
  _model_status('running',budget=ledger.totals())
  budget=ledger.totals();v_reserve=semantic.micro(semantic.reserve_cost('google/gemini-3.8-flash'))
  verify_now=min(budget['today_available_micro'],max(0,budget['lifetime_cap_micro']-budget['lifetime_micro']))>=v_reserve
  stats=worker.run_cycle(editorial_model_candidates(limit=4,ledger=True,verify_now=verify_now),limit=4)
  budget=ledger.totals()
  phase='halted' if any(k.startswith('halted_') or k.endswith('_uncertain') or k.endswith('_overrun') for k in stats) else 'idle'
  if stats.get('paused_pending'):phase='paused_pending'
  _model_status(phase,stats,budget)
  return stats
 except Exception:
  # No response/key/exception text in logs; service collectors continue.
  _model_status('local_failure')
  return {}

def editorial_model_suggestions(event_id,revision):
 if not _model_db_valid():return []
 packet=editorial_model_current(event_id)
 if not packet or packet['revision']!=revision:return []
 try:
  digest=semantic.canonical(packet)
  uri=(DATA/MODEL_DB_NAME).as_uri()+'?mode=ro'
  with sqlite3.connect(uri,uri=True,timeout=2) as c:
   rows=c.execute('SELECT stage,suggestion FROM suggestions WHERE event_id=? AND revision=? AND payload_sha=? ORDER BY stage',(event_id,revision,digest)).fetchall()
  out=[]
  for stage,raw in rows:
   if stage not in ('cheap','verify'):continue
   v=json.loads(raw)
   result=semantic.validate(packet['payload'],{k:v[k] for k in semantic.model_fields(packet['payload'])})
   if v==result:out.append(dict(stage=stage,**result))
  return out
 except (sqlite3.Error,ValueError,KeyError,TypeError):return []
