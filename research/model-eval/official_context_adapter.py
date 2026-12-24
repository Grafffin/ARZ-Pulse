# First-party public announcements are separate source statements, not proofs
# that announced events actually happened; no raw text to models or result store.
MODEL_TG_TOPICS={'update':'обновления','operations':'технические работы','event':'события','economy':'экономика'}
def _model_official_id(eid):
 return isinstance(eid,str) and re.fullmatch(r'official_tg:([1-9][0-9]{12,19}):([1-9][0-9]{0,9})',eid)
def _model_official_peer(c):
 peer,why=editorial_official_tg_availability(c)
 if why!='ok' or peer is None:return None
 proof=c.execute('SELECT proof FROM official_tg_identity WHERE handle=?',(EDITORIAL_OFFICIAL_TG_HANDLE,)).fetchone()
 return peer if proof and proof[0] in ('primary','active_alias') else None

def _model_announcement_context(text,categories):
 # Local lexical extraction only. Values mean percentages *mentioned* near
 # the discount wording, not an actual verified offer. Strip URLs/handles
 # before detecting them; never send sentences or arbitrary text.
 clean=re.sub(r'https?://\S+|(?:www\.)\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|@[A-Za-z0-9_]+','',text,flags=re.I).casefold().replace('ё','е')
 signals={v for k,v in {'update':'update_mentioned','operations':'maintenance_mentioned','event':'event_mentioned','economy':'offer_mentioned'}.items() if k in categories}
 for tag,pattern in (('start_mentioned',r'(?<![а-я])(?:стартует|начинается|откроется|начнутся)'),('end_mentioned',r'(?<![а-я])(?:завершится|закончится|завершается|закроется)'),('reward_mentioned',r'(?<![а-я])(?:награда|призы|подарок|подарки)'),('discount_mentioned',r'(?<![а-я])скидк')):
  if re.search(pattern,clean):signals.add(tag)
 metrics=[]
 if 'discount_mentioned' in signals:
  for m in re.finditer(r'(?<![а-я])скидк[а-я]*[^!?.;\n%0-9]{0,40}?(?:(до)\s+)?([1-9][0-9]{0,2})\s*%',clean):
   value=int(m[2])
   if not 1<=value<=100:continue
   # The wording before the number is checked explicitly; the optional
   # qualifier cannot be lost to a greedy generic prefix.
   lead=m[0][:m.start(2)-m.start()].rstrip()
   qualifier='up_to_mentioned' if re.search(r'(?<![а-я])до$',lead) else 'exact_mentioned'
   row=dict(metric='discount_percent',value=value,qualifier=qualifier)
   if row not in metrics:metrics.append(row)
   if len(metrics)>=3:break
 return dict(signals=sorted(signals),metrics=metrics)

def _model_official_packet(peer,mid,text,rev):
 if type(peer) is not int or peer>=-1000000000000 or type(mid) is not int or not 1<=mid<=2**31-1 or type(rev) is not int or not 1<=rev<=2**31-1 or not isinstance(text,str) or not 1<=len(text)<=16000:return None
 categories=editorial_official_tg_tags(text)
 if categories==['other']:return None
 topics=sorted(editorial_topic_tags(text)|{MODEL_TG_TOPICS[t] for t in categories if t in MODEL_TG_TOPICS})[:10]
 return semantic.build_packet(local_event_id=f'official_tg:{-peer}:{mid}',revision=rev,kind='official_update',reason='ready',verification='official_reference',topics=topics,
  sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],announcement=_model_announcement_context(text,categories))
def _model_official_current(c,eid,now):
 match=_model_official_id(eid)
 if not match:return None
 peer=_model_official_peer(c)
 if peer is None or -peer!=int(match[1]):return None
 mid=int(match[2])
 row=c.execute("""SELECT m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
  WHERE m.chat=? AND m.id=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000""",
  (peer,mid,now-3*86400,now)).fetchone()
 return _model_official_packet(peer,mid,row[0],row[1]) if row else None
def _model_official_candidates(c,now,limit,ledger,verify_now=True):
 peer=_model_official_peer(c)
 if peer is None:return []
 rows=c.execute("""SELECT m.id,m.text,l.revision,m.ts FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000
 ORDER BY m.ts,m.id LIMIT 201""",(peer,now-3*86400,now)).fetchall()
 if len(rows)>200:return [] # can't guarantee dedup within bounded hot window
 groups={}
 for mid,text,rev,ts in rows:
  p=_model_official_packet(peer,mid,text,rev)
  if p is None or not semantic.announcement_model_needed(p['payload']):continue
  # The hash never leaves local selection and is not stored. Keep earliest
  # representative so a new identical repost does not trigger a new job.
  signature=hashlib.sha256(' '.join(text.casefold().split()).encode()).digest()
  groups.setdefault(signature,(p,ts))
 out=[]
 for p,_ in sorted(groups.values(),key=lambda x:x[1],reverse=True):
  if ledger:
   args=(p['local_event_id'],p['revision'])
   if c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='cheap'",args).fetchone():
    high=c.execute("SELECT 1 FROM model_local.suggestions WHERE event_id=? AND revision=? AND stage='cheap' AND json_extract(suggestion,'$.priority')='high'",args).fetchone()
    if not verify_now or not high or c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='verify'",args).fetchone():continue
  out.append(p)
  if len(out)>=limit:break
 return out


def _model_official_display(peer,item,now):
 # Desk may show the most recent identical repost, while the worker keeps the
 # earliest current representative to avoid duplicate spend. Bind any shown
 # recommendation explicitly to the original post, never to the repost.
 try:mid=editorial_tg_url(item['url'])[1]
 except (ValueError,TypeError,KeyError):return
 eid=f'official_tg:{-peer}:{mid}'
 with db() as c:current=_model_official_current(c,eid,now)
 if not current:
  with db() as c:
   if _model_official_peer(c)!=peer:return
   row=c.execute("SELECT m.text FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=? AND l.revision IS NULL AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000",(peer,mid,now-3*86400,now)).fetchone()
  if not row or not isinstance(row[0],str):return
  categories=editorial_official_tg_tags(row[0])
  if categories==['other']:return
  context=_model_announcement_context(row[0],categories)
  item['model_context']=context;item['local_model_angle']=semantic.announcement_baseline({'announcement':context,'gate_reason':'ready'})
  item['model_context_unversioned']=True;item['model_needed']=False;return
 if current['revision']!=item['revision']:return
 item['model_context']=current['payload'].get('announcement',{})
 item['local_model_angle']=semantic.announcement_baseline(current['payload'])
 item['model_needed']=semantic.announcement_model_needed(current['payload'])
 item['model_suggestions']=editorial_model_suggestions(eid,item['revision'])
 if item['model_suggestions'] or not _model_db_valid():return
 with db() as c:
  if _model_official_peer(c)!=peer:return
  row=c.execute("SELECT m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=? AND l.deleted=0",(peer,mid)).fetchone()
  if not row or row[1]!=item['revision'] or not isinstance(row[0],str) or not 1<=len(row[0])<=16000:return
  # The same literal text (whitespace/case normalized) is a duplicate, not a
  # new claim. Exact source ID/revision of the original remains in local UI.
  target=' '.join(row[0].casefold().split())
  rows=c.execute("SELECT m.id,m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000 ORDER BY m.ts,m.id LIMIT 201",(peer,now-3*86400,now)).fetchall()
  if len(rows)>200:return
  original=next(((oid,orev) for oid,text,orev in rows if isinstance(text,str) and ' '.join(text.casefold().split())==target),None)
 if not original or original[0]==mid:return
 origin_id,origin_rev=original
 suggestions=editorial_model_suggestions(f'official_tg:{-peer}:{origin_id}',origin_rev)
 if suggestions:
  item['model_suggestions']=suggestions;item['model_origin']='https://t.me/'+EDITORIAL_OFFICIAL_TG_HANDLE+'/'+str(origin_id)
