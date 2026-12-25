#!/usr/bin/env python3
"""One-shot owner audit. SELECT-only on existing SQLite databases; fixed local
GET endpoints. No provider/model calls, key disclosure, database export or
production reconfiguration. Public game statements are attributed, not facts.
"""
import ast,base64,collections,contextlib,datetime,hashlib,json,os,pathlib,pwd,re,sqlite3,stat,time,types,urllib.error,urllib.parse,urllib.request
ROOT=pathlib.Path('/opt/arzpulse')
BACKUP=pathlib.Path('/var/backups/arzpulse-deploy/forum-v8-pilot-w7zpcevv/pulse.db')
REPORT=pathlib.Path('/home/arzpulse-deploy/arz-news-audit-2026-12-25-0900.json')
APP_SHA='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
RADAR_SHA='de294b7775569272fff67f862ccb1c00d1c3cf928039b779615660112f0f2a72'
SEMANTIC_SHA='75b3f32e6e67787cd472e1311e0dceef080d56ff0858d4b634dd724dca62050f'
SNAPSHOT=1798174292
D=86400
MAX_PUBLIC_SCAN=10000
MAX_SHORTLIST=24
MAX_BRIEFS=12
DAY=lambda t:datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat() if t else None
ID=re.compile(r'forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}')
HANDLE=re.compile(r'[a-z][a-z0-9_]{3,31}')
SAFE_URLS=(
 re.compile(r'https://forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/?)'),
 re.compile(r'https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}'),
 re.compile(r'https://(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}'),
 re.compile(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+'),
)
RISK=re.compile(r'(?i)(?:\b(?:паспорт|снилс|инн|телефон|номер телефона|номер карты|адрес проживания|настоящее имя|реальное имя|фамилия|доксинг|деанон|домашний адрес|прописка)\b|\bsk-or-v1-[a-z0-9_-]+|\b(?:api[_ -]?key|пароль|токен доступа|seed phrase)\b|\b\d{3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b)')
REDACT=re.compile(r'(?i)(?:https?://\S+|www\.\S+|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?<!\w)@[a-z0-9_]{3,}|(?:\+\d{1,3}[\s()-]*)?(?:\d[\s()-]*){11,})')
TOPICS={
 'sanction':r'\b(?:бан\w*|разбан\w*|забан\w*|заблок\w*|разблок\w*|блокиров\w*|наказан\w*|амнисти\w*)\b',
 'complaint':r'\b(?:жалоб\w*|апелляц\w*|чсп|чс|отстран\w*|сняли с должности|снят с должности|выговор)\b',
 'property':r'\b(?:аукцион\w*|отель\w*|недвижимост\w*|бизнес\w*|имуществ\w*|миллиард\w*|млрд|триллион\w*)\b',
 'conflict':r'\b(?:скандал\w*|конфликт\w*|расследован\w*|обман\w*|дюп\w*|откат\w*|читер\w*)\b',
 'game_event':r'\b(?:обновлен\w*|патч\w*|ивент\w*|сервера?\s+откры\w*|компенсац\w*|перенос\w*|наград\w*)\b'}
GAME_CONTEXT=re.compile(r'(?i)\b(?:аризон\w*|арз|arizona|arz|сервер\w*|игр\w*|игрок\w*|админ\w*|аккаунт\w*|персонаж\w*|бан\w*|разбан\w*|жалоб\w*|аукцион\w*|вирт\w*|аз-?коин\w*|vc\$|sa\$|rp|дюп\w*|промокод\w*)\b')
PROMO=re.compile(r'(?i)\b(?:куплю|продам|скупаю|обменяю|розыгрыш|подпишитесь|вступайте|реклама|промокод)\b')
def sanitize(v,limit=240):
 if not isinstance(v,str) or not v.strip() or RISK.search(v):return None
 v=REDACT.sub('[скрыто]',v)
 return ' '.join(v.split())[:limit] or None
def url(v):
 return v if isinstance(v,str) and any(r.fullmatch(v) for r in SAFE_URLS) else None
def topic_tags(v):
 return [k for k,p in TOPICS.items() if re.search(p,v,re.I)]
def brief_key(href):
 if not isinstance(href,str):return None
 u=urllib.parse.urlsplit(href)
 if u.scheme or u.netloc or u.fragment or u.path!='/editorial-brief':return None
 q=urllib.parse.parse_qs(u.query)
 if set(q)!={'id','revision'} or any(len(x)!=1 for x in q.values()):return None
 i,r=q['id'][0],q['revision'][0]
 return (i,int(r)) if ID.fullmatch(i) and re.fullmatch(r'[1-9][0-9]{0,9}',r) else None
def checked_source(path,expected):
 raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('installed_code_changed:'+path.name)
 return ast.parse(raw)
def resolver(app,radar,now):
 tree=checked_source(app,APP_SHA)
 fn={'editorial_tg_policy','editorial_tg_public_peer','editorial_observed_tg_handles'}
 constants={'TG_EDITORIAL_LEGACY_ALLOWLIST','EDITORIAL_OFFICIAL_TG_HANDLE','OFFICIAL_TG_PROOF_TTL'}
 body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in fn or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets)]
 if len(body)!=6:raise ValueError('public_resolver_changed')
 scope={'time':types.SimpleNamespace(time=lambda:now),'json':json,'re':re}
 exec(compile(ast.Module(body=body,type_ignores=[]),'audited_public_resolver','exec'),scope)
 rd=checked_source(radar,RADAR_SHA)
 body=[n for n in rd.body if isinstance(n,ast.FunctionDef) and n.name in ('tokens','classify','normalized_copy') or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('STOP','TOPICS') for t in n.targets)]
 if len(body)!=5:raise ValueError('radar_logic_changed')
 rs={'re':re,'hashlib':hashlib};exec(compile(ast.Module(body=body,type_ignores=[]),'audited_radar_classifier','exec'),rs)
 return scope['editorial_observed_tg_handles'],scope['editorial_tg_public_peer'],rs['classify']
@contextlib.contextmanager
def ro(path,immutable=False):
 if path.is_symlink() or not path.is_file():raise ValueError('database_missing_or_nonregular:'+path.name)
 with contextlib.closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro'+('&immutable=1' if immutable else ''),uri=True,timeout=4)) as c:
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  yield c
def tables(c):return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
def cnt(c,sql,args=()):return c.execute(sql,args).fetchone()[0]
def rows(c,sql,args=()):return c.execute(sql,args).fetchall()
def msg_stats(c,now):
 # Legacy header literally counts rows in messages; archive and seen are
 # different denominators. No timestamp on seen; history/deletion/ignored
 # reconstruction is impossible for all seen IDs.
 n,lo,hi=rows(c,'SELECT count(*),min(ts),max(ts) FROM messages')[0]
 seen=cnt(c,'SELECT count(*) FROM seen')
 archived=rows(c,"SELECT value FROM counters WHERE name='archived'")
 kinds=dict(rows(c,"SELECT CASE WHEN trim(coalesce(text,''))='' AND media=0 THEN 'empty_no_media' WHEN trim(coalesce(text,''))='' THEN 'media_only' WHEN media=1 THEN 'text_and_media' ELSE 'text_only' END,count(*) FROM messages GROUP BY 1"))
 life=dict(rows(c,"SELECT CASE WHEN deleted=1 THEN 'deleted' WHEN revision>1 THEN 'changed_revision' WHEN edit_ts>0 THEN 'edit_timestamp_only' ELSE 'original_observed' END,count(*) FROM message_lifecycle GROUP BY 1"))
 hot_life=dict(rows(c,"SELECT CASE WHEN l.chat IS NULL THEN 'lifecycle_unknown' WHEN l.deleted=1 THEN 'deleted' WHEN l.revision>1 THEN 'changed_revision' WHEN l.edit_ts>0 THEN 'edit_timestamp_only' ELSE 'original_observed' END,count(*) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id GROUP BY 1"))
 return dict(header_messages=n,oldest_message_ts=lo,newest_message_ts=hi,archive_counter=archived[0][0] if archived else 0,
  seen_unique_ids_lifetime=seen,seen_not_hot=cnt(c,'SELECT count(*) FROM seen s WHERE NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=s.chat AND m.id=s.id)'),
  hot_not_seen=cnt(c,'SELECT count(*) FROM messages m WHERE NOT EXISTS(SELECT 1 FROM seen s WHERE s.chat=m.chat AND s.id=m.id)'),
  hot_by_content=kinds,lifecycle_all=life,lifecycle_hot=hot_life,
  windows_by_publication={str(hours):cnt(c,'SELECT count(*) FROM messages WHERE ts BETWEEN ? AND ?',(now-hours*3600,now)) for hours in (24,72)},
  repeats_ingest_count=None,ignored_service_count=None,received_total=None,archived_distinct_ids=None,
  reasons=['seen_has_no_time_or_skip_reason','messages_ts_is_source_publication_not_ingest_timestamp','archive_counter_counts_rows_not_verified_unique','edits_do_not_add_message_rows'])
def public_stage(c,now,handles,peer_for,classify):
 # Resolve using exact installed public-policy gate, then never select text
 # from any other peer. Peer IDs are local only and not exported.
 peers={}
 for h in handles(c,512):
  p=peer_for(c,h)
  if p is not None and HANDLE.fullmatch(h):peers.setdefault(p,h)
 if not peers:return dict(eligible_public_sources=0,windows={},source_counts=[],shortlist=[],reason='no_verified_public_sources')
 q=','.join('?' for _ in peers)
 gate=f"m.chat IN ({q}) AND NOT EXISTS(SELECT 1 FROM message_lifecycle l WHERE l.chat=m.chat AND l.id=m.id AND l.deleted=1)"
 params=tuple(peers)
 base=f"FROM messages m WHERE {gate}"
 eligible=cnt(c,'SELECT count(*) '+base,params)
 source_counts=[dict(handle=peers[p],hot=n,day=d) for p,n,d in rows(c,f'SELECT m.chat,count(*),sum(m.ts BETWEEN ? AND ?) {base} GROUP BY m.chat',(now-D,now,*params))]
 source_counts.sort(key=lambda x:-x['day'])
 info=dict(eligible_public_sources=len(peers),eligible_hot=eligible,excluded_hot=cnt(c,'SELECT count(*) FROM messages')-eligible,source_counts=source_counts,windows={})
 available=tables(c)
 for hours in (24,72):
  cutoff=now-hours*3600
  n=cnt(c,f'SELECT count(*) {base} AND m.ts BETWEEN ? AND ?',(*params,cutoff,now))
  statrow={'eligible_current':n}
  if 'radar' in available:
   join=f"FROM messages m JOIN radar r ON r.chat=m.chat AND r.id=m.id LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id LEFT JOIN image_ocr o ON o.path=a.path WHERE {gate} AND m.ts BETWEEN ? AND ?"
   a=(*params,cutoff,now)
   statrow.update(radar_scored=cnt(c,'SELECT count(*) '+join,a),score_ge40=cnt(c,'SELECT count(*) '+join+' AND r.score>=40',a),
    length_gate=cnt(c,'SELECT count(*) '+join+" AND r.score>=40 AND length(coalesce(m.text,'')||coalesce(o.text,''))>=20",a),
    short_high_score=cnt(c,'SELECT count(*) '+join+" AND r.score>=40 AND length(coalesce(m.text,'')||coalesce(o.text,''))<20",a),spam_scored=cnt(c,'SELECT count(*) '+join+' AND r.spam=1',a))
   statrow['not_scored']=n-statrow['radar_scored']
   statrow['actual_radar_time_window_hours']=24
  info['windows'][str(hours)]=statrow
 # Exact current group membership from persisted current radar, not raw group summary.
 group_members=set();group_counts=0
 if 'radar_events' in available:
  for members, in rows(c,'SELECT members FROM radar_events'):
   try:
    items=json.loads(members)
    if isinstance(items,list):
     for pair in items:
      if isinstance(pair,list) and len(pair)==2 and pair[0] in peers and type(pair[1]) is int:group_members.add(tuple(pair))
   except (TypeError,ValueError):pass
   group_counts+=1
 info.update(radar_actual_groups=group_counts,radar_public_member_refs=len(group_members),
  radar_member_current_day=sum(bool(cnt(c,'SELECT count(*) FROM messages m WHERE m.chat=? AND m.id=? AND m.ts BETWEEN ? AND ? AND NOT EXISTS(SELECT 1 FROM message_lifecycle l WHERE l.chat=m.chat AND l.id=m.id AND l.deleted=1)',(*k,now-D,now))) for k in group_members),
  exact_current_tg_pointers=cnt(c,"SELECT count(*) FROM editorial_tg_pointers p JOIN editorial_events e ON e.event_id=p.event_id AND e.revision=p.event_revision JOIN message_lifecycle l ON l.chat=p.peer AND l.id=p.message_id AND l.revision=p.message_revision AND l.deleted=0") if 'editorial_tg_pointers' in available else None)
 # A small source-bound candidate review set. Classifier helps find material,
 # does not deem it news. Public messages only; no private-peer text selected.
 query=f"""SELECT m.chat,m.id,m.ts,substr(coalesce(m.text,''),1,4000),m.media,
 r.score,r.category,coalesce(l.revision,1),EXISTS(SELECT 1 FROM editorial_tg_pointers p JOIN editorial_events e ON e.event_id=p.event_id AND e.revision=p.event_revision WHERE p.peer=m.chat AND p.message_id=m.id AND p.message_revision=coalesce(l.revision,1))
 FROM messages m LEFT JOIN radar r ON r.chat=m.chat AND r.id=m.id LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE {gate} AND m.ts BETWEEN ? AND ? ORDER BY m.ts DESC,m.chat,m.id LIMIT ?"""
 pool=rows(c,query,(*params,now-3*D,now,MAX_PUBLIC_SCAN+1))
 info['review_sample']=dict(scanned=min(len(pool),MAX_PUBLIC_SCAN),truncated=len(pool)>MAX_PUBLIC_SCAN,window_hours=72,public_only=True)
 candidates=[];digests=set();topic_counts=collections.Counter();rejected=collections.Counter()
 for p,i,t,body,media,score,category,rev,linked in pool[:MAX_PUBLIC_SCAN]:
  if not isinstance(body,str) or not body.strip():rejected['no_source_text']+=1;continue
  tags=topic_tags(body)
  if not tags or not GAME_CONTEXT.search(body):rejected['no_game_news_topic']+=1;continue
  if RISK.search(body):rejected['privacy_filter']+=1;continue
  if PROMO.search(body) and not any(x in tags for x in ('sanction','complaint','conflict')):rejected['promo_or_trade']+=1;continue
  # Pick a source sentence with game signal rather than blindly cutting the lead.
  segments=[s for s in re.split(r'(?<=[.!?])\s+|\n+',body) if topic_tags(s)]
  statement=sanitize(' '.join(segments[:2]) if segments else body,340)
  if not statement or len(statement)<15:rejected['no_safe_excerpt']+=1;continue
  digest=hashlib.sha256(' '.join(body.casefold().split()).encode()).digest()
  if digest in digests:rejected['exact_text_copy']+=1;continue
  digests.add(digest)
  for tag in tags:topic_counts[tag]+=1
  lexical,_cats,spam=classify(body,media)
  priority=sum({'sanction':8,'complaint':6,'property':4,'conflict':5,'game_event':3}[x] for x in tags)+(2 if t>=now-D else 0)+(2 if linked else 0)
  candidates.append((priority,t,p,dict(url=f'https://t.me/{peers[p]}/{i}',published_ts=t,source_kind='verified_public_broadcast',topics=tags,source_statement_excerpt=statement,stored_revision=rev,radar_score=score,radar_grouped=(p,i) in group_members,editorial_exact_pointer=bool(linked),lexical_score=lexical,not_verified=True)))
 # Diversity: prioritize topic/strength but limit any one channel to 3.
 candidates.sort(reverse=True,key=lambda x:(x[0],x[1]))
 counts=collections.Counter();selected=[]
 for _,_,p,item in candidates:
  if counts[p]>=3:continue
  selected.append(item);counts[p]+=1
  if len(selected)>=MAX_SHORTLIST:break
 info['review_sample'].update(topic_candidates=len(candidates),topics=dict(topic_counts),excluded=dict(rejected),selected=len(selected))
 info['shortlist']=selected
 return info
def ext_stage(c,now,yt=False):
 t=tables(c)
 out={'providers':[]}
 for provider,n,first,last,new,changed,seen,base in rows(c,"SELECT provider,count(*),min(first_seen),max(last_seen),sum(first_seen BETWEEN ? AND ?),sum(revision>1),sum(last_seen BETWEEN ? AND ?),sum(baseline=1) FROM external_entries GROUP BY provider",(now-D,now,now-D,now)):
  out['providers'].append(dict(provider=provider,retained_unique=n,first_seen_min=first,last_seen_max=last,first_seen_24h=new,revision_gt1=changed,last_seen_24h=seen,baseline_flag=base))
 out['source_refs_total']=cnt(c,'SELECT count(*) FROM external_refs')
 if yt:
  out.update(description_checks=dict(rows(c,'SELECT state,count(*) FROM youtube_description_check GROUP BY state')),reviews=dict(rows(c,'SELECT state,count(*) FROM video_review GROUP BY state')),forum_citations=cnt(c,'SELECT count(*) FROM youtube_forum_citations'),official_citations=cnt(c,'SELECT count(*) FROM youtube_official_citations'))
  return out
 out['intake_counters_lifetime']=dict(rows(c,"SELECT name,value FROM counters WHERE name IN ('editorial_intake_new','editorial_intake_existing','editorial_intake_excluded','editorial_intake_dirty','editorial_intake_ignored','editorial_revision_forum_activity_only','editorial_revision_forum_content_or_state','editorial_revision_forum_new','editorial_revision_forum_scope_only') OR name LIKE 'editorial_intake_%'"))
 out['forum_details']=dict(rows(c,'SELECT d.phase,count(*) FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 GROUP BY d.phase'))
 out['forum_knowledge_observations']=dict(rows(c,'SELECT role,count(*) FROM knowledge_forum_observations WHERE observed BETWEEN ? AND ? GROUP BY role',(now-D,now)))
 out['forum_knowledge_all']=dict(rows(c,'SELECT role,count(*) FROM knowledge_forum_observations GROUP BY role'))
 out['forum_typed_observations_24h']=cnt(c,'SELECT count(DISTINCT o.token) FROM knowledge_forum_observations o JOIN knowledge_forum_facts f ON f.token=o.token WHERE observed BETWEEN ? AND ?',(now-D,now))
 out['editorial_events']=[dict(kind=k,verification=v,retained=n,new_24h=f,updated_24h=u) for k,v,n,f,u in rows(c,'SELECT kind,verification,count(*),sum(first_seen BETWEEN ? AND ?),sum(updated BETWEEN ? AND ?) FROM editorial_events GROUP BY kind,verification',(now-D,now,now-D,now))]
 out['editorial_members']=dict(rows(c,'SELECT provider,count(*) FROM editorial_members GROUP BY provider'))
 out['dirty']=cnt(c,'SELECT count(*) FROM editorial_dirty')
 out['current_relations']=cnt(c,'SELECT count(*) FROM editorial_relations r JOIN editorial_events a ON a.event_id=r.source_id AND a.revision=r.source_revision JOIN editorial_events b ON b.event_id=r.target_id AND b.revision=r.target_revision')
 out['current_review_states']=dict(rows(c,'SELECT r.state,count(*) FROM editorial_review r JOIN editorial_events e ON e.event_id=r.event_id AND e.revision=r.revision GROUP BY r.state'))
 out['official_docs']=dict(rows(c,'SELECT state,count(*) FROM knowledge_documents GROUP BY state'))
 out['story_candidates']=dict(rows(c,'SELECT state,count(*) FROM knowledge_story_candidates GROUP BY state'))
 out['forum_due']=dict(rows(c,"SELECT d.phase,count(*) FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 WHERE d.due<=? GROUP BY d.phase",(now,)))
 return out
def forum_shortlist(c,now):
 # Distinct recent current source observations, no forum text reconstruction.
 # Exact dates are retained; title is explicitly a source label not a claim.
 pool=rows(c,"""SELECT o.thread_id,o.post_id,o.role,o.source_date,o.observed,e.revision,e.title,e.scope,e.verification,f.kind,f.value
 FROM knowledge_forum_observations o JOIN knowledge_forum_facts f ON f.token=o.token
 JOIN external_entries x ON x.provider=o.provider AND x.remote_id=CASE WHEN o.provider='forum_result' THEN o.post_id ELSE o.thread_id END AND x.revision=o.source_revision
 JOIN editorial_events e ON e.event_id='forum:'||o.thread_id AND e.kind IN ('complaint','auction')
 WHERE o.shape='both' AND o.observed BETWEEN ? AND ?
 AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=x.provider AND r.remote_id=x.remote_id)
 AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
 AND o.id=(SELECT max(j.id) FROM knowledge_forum_observations j WHERE j.provider=o.provider AND j.thread_id=o.thread_id AND j.post_id=o.post_id AND j.role=o.role AND j.source_revision=o.source_revision)
 AND (o.role='original_statement' AND EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision AND d.original_id=o.post_id)
 OR o.role='reply_statement' AND EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision AND d.post_id=o.post_id AND d.phase='done')
 OR o.role='auction_result_statement' AND EXISTS(SELECT 1 FROM auction_checks a WHERE a.thread_id=o.thread_id AND a.post_id=o.post_id AND a.revision=o.source_revision AND a.state IN ('agreement','partial')))
 ORDER BY o.observed DESC,o.thread_id LIMIT 2001""",(now-3*D,now))
 candidates={}
 for tid,pid,role,date,observed,rev,title,scope,verification,k,v in pool[:2000]:
  if not re.fullmatch(r'[1-9][0-9]{0,19}',tid) or not re.fullmatch(r'[1-9][0-9]{0,19}',pid):continue
  if k=='administrative_statement_mentioned' and v in ('review_closed','procedural_review'):continue
  if k not in ('outcome_phrase_mentioned','administrative_statement_mentioned','game_amount_mentioned','penalty_duration_mentioned','rule_reference_mentioned','game_mechanic_mentioned','auction_start_bid_mentioned','auction_step_mentioned','auction_stake_mentioned'):continue
  if not isinstance(v,str) or not re.fullmatch(r'[A-Za-zа-яА-ЯёЁ0-9_:.+% $-]{1,100}',v):continue
  q=candidates.setdefault(tid,dict(event_key='forum:'+tid,revision=rev,title_as_source_label=sanitize(title,160),server_not_verified=sanitize(scope,80),verification=verification,typed_statements=[],observed_at=observed,source_url=f'https://forum.arizona-rp.com/threads/{tid}/'))
  f=dict(role=role,kind=k,value=v,source_date=sanitize(str(date),60),url=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}')
  if f not in q['typed_statements'] and len(q['typed_statements'])<12:q['typed_statements'].append(f)
 def priority(x):
  facts=x['typed_statements']
  return sum((6 if f['value'] in ('penalty_removed','penalty_error','staff_action') else 4 if f['kind'] in ('game_amount_mentioned','auction_stake_mentioned') else 2 if f['kind'] in ('outcome_phrase_mentioned','penalty_duration_mentioned') else 1) for f in facts)
 ordered=sorted(candidates.values(),key=lambda q:(priority(q),q['observed_at']),reverse=True)
 return dict(typed_rows_reviewed=min(len(pool),2000),truncated=len(pool)>2000,window_hours=72,distinct_candidate_threads=len(ordered),entries=ordered[:20])
def model_stage(c,now):
 r={}
 r['window_basis']='created timestamp; reservations are not exact provider-call telemetry'
 sql="""SELECT model,stage,status,count(*),sum(reserved),sum(coalesce(charged,0)),sum(charged>0),
 sum(CASE WHEN s.event_id IS NOT NULL THEN 1 ELSE 0 END)
 FROM reservations z LEFT JOIN suggestions s ON s.event_id=z.event_id AND s.revision=z.revision AND s.payload_sha=z.payload_sha AND s.stage=z.stage %s GROUP BY model,stage,status"""
 # Qualify overlapping columns in query.
 sql=sql.replace('SELECT model,stage,status','SELECT z.model,z.stage,z.status').replace('GROUP BY model,stage,status','GROUP BY z.model,z.stage,z.status')
 def group(where,args):
  return [dict(model=m,stage=s,status=k,reservations=n,reserved_micro=a,charged_micro=b,positive_charge=pos or 0,saved_suggestion=ok or 0) for m,s,k,n,a,b,pos,ok in rows(c,sql%where,args)]
 r['lifetime']=group('',());r['rolling_24h']=group('WHERE z.created BETWEEN ? AND ?',(now-D,now))
 r['saved_total']=dict(rows(c,'SELECT stage,count(*) FROM suggestions GROUP BY stage'))
 r['saved_24h']=dict(rows(c,'SELECT stage,count(*) FROM suggestions WHERE created BETWEEN ? AND ? GROUP BY stage',(now-D,now)))
 r['halt_flag_present']=bool(cnt(c,"SELECT count(*) FROM flags WHERE name='halt'"))
 r['benchmark_runs']={}
 for tab in ('story_benchmark_runs','forum_benchmark_runs','story_shadow_runs'):
  if tab in tables(c):
   r['benchmark_runs'][tab]=[dict(model=m,status=s,rows=n,charged_micro=b) for m,s,n,b in rows(c,f'SELECT model,status,count(*),sum(coalesce(charged,0)) FROM {tab} GROUP BY model,status')]
 r['provider_calls_exact']=None;r['invalid_vs_stale_after_call']=None;r['production_token_usage_retained']=False
 return r
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def local_get(path,token=None):
 # Fixed allowlist, no redirects, loopback only, never log auth or payloads.
 u=urllib.parse.urlsplit(path)
 paths={'/editorial-desk','/editorial-brief','/editorial-workspace-v1','/editorial-model-preview','/healthz/editorial-diagnostics','/healthz/editorial-model'}
 if u.scheme or u.netloc or u.fragment or u.path not in paths:return {'_error':'route_not_allowed'}
 headers={'Accept':'application/json'}
 if token is not None:headers['Authorization']='Basic '+base64.b64encode(('admin:'+token).encode()).decode()
 try:
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
  with opener.open(urllib.request.Request('http://127.0.0.1:8788'+path,headers=headers),timeout=15) as f:
   raw=f.read(3*1024*1024+1)
   if len(raw)>3*1024*1024:return {'_error':'body_cap'}
   x=json.loads(raw);return x if isinstance(x,dict) else {'_error':'schema'}
 except urllib.error.HTTPError as e:return {'_error':'http_'+str(e.code)}
 except (OSError,ValueError,UnicodeError):return {'_error':'local_read_failed'}
def safe_facts(outline):
 if not isinstance(outline,dict):return None
 facts=[]
 for f in outline.get('facts',[])[:12]:
  if not isinstance(f,dict):continue
  # App-generated local attributed fact text, no raw user notes.
  ref=url(f.get('source_url') or f.get('url'));s=sanitize(f.get('attributed_text') or f.get('text') or f.get('statement'),320)
  if ref and s:facts.append(dict(text=s,source_url=ref,source_date=sanitize(str(f.get('source_date') or f.get('date') or ''),60),section=sanitize(f.get('section'),40)))
 return dict(state=outline.get('state'),heading=sanitize(outline.get('heading')),facts=facts,missing=[x for x in outline.get('missing',[])[:20] if isinstance(x,str) and re.fullmatch(r'[a-z_]{2,80}',x)],publication_ready=False)
def safe_brief(b):
 if '_error' in b:return b
 # Extract source links and canonical typed fields only. Never forward raw
 # source bodies, notes, identifiers unrelated to the public game post.
 refs=[]
 for x in b.get('source_records',[])[:20]:
  if isinstance(x,dict):
   for key in ('url','reply_url'):
    u=url(x.get(key))
    if u:refs.append(dict(url=u,provider=x.get('provider'),source_date=sanitize(str(x.get('source_date') or x.get('published_label') or x.get('reply_date') or ''),60)))
 facts=[]
 for item in b.get('forum_source_statements',[])[:15]:
  if not isinstance(item,dict):continue
  u=url(item.get('source_url') or item.get('url'))
  for f in item.get('facts',[])[:12]:
   k,v=f.get('kind'),f.get('value')
   if k in ('outcome_phrase_mentioned','administrative_statement_mentioned','game_amount_mentioned','penalty_duration_mentioned','rule_reference_mentioned','game_mechanic_mentioned','auction_start_bid_mentioned','auction_step_mentioned') and isinstance(v,str) and re.fullmatch(r'[A-Za-zа-яА-ЯёЁ0-9_:.+% $-]{1,100}',v):
    facts.append(dict(kind=k,value=v,role=item.get('role'),url=u,source_date=sanitize(str(item.get('source_date') or ''),60)))
 auction=b.get('auction_editorial_packet') or {}
 sale=[]
 for e in auction.get('evidence',[])[:5]:
  a=e.get('game_alias');amount=e.get('amount');currency=e.get('currency')
  if isinstance(a,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9]{1,17}_[A-Za-z][A-Za-z0-9]{1,17}',a) and isinstance(amount,str) and re.fullmatch(r'[1-9][0-9]{0,18}',amount):
   sale.append(dict(game_alias_as_stated=a,amount=amount,currency=currency if currency in ('SA$','VC$','AZ','currency_unspecified_dollar_symbol') else None,source_url=url(e.get('source_url')),source_date=sanitize(str(e.get('source_date') or ''),60),complete_fields=bool(e.get('complete_fields'))))
 return dict(kind=b.get('kind'),verification=b.get('verification'),scope=sanitize(b.get('server_labels_not_verified'),80),title=sanitize(b.get('headline_as_source_label'),160),source_refs=refs[:20],typed_forum_facts=facts[:24],auction_source_statements=sale,local_outline=safe_facts(b.get('local_editorial_outline')),current_relation_count=len([r for r in b.get('related_events',[]) if isinstance(r,dict) and r.get('current')]),current_public_tg_pointers=[dict(url=url(r.get('url')),publication_date=sanitize(str(r.get('publication_date') or ''),60)) for r in b.get('telegram_pointers',[])[:6] if isinstance(r,dict) and r.get('current') and url(r.get('url'))],conflict=bool((b.get('forum_case_timeline') or {}).get('outcome_conflict') or auction.get('conflict')),original_context=(b.get('original_statement_context') or {}).get('topics',[]),must_verify=[sanitize(x,160) for x in b.get('must_verify',[])[:6] if isinstance(x,str)],publication_ready=False)
def desk_audit(token,forum_candidates=()):
 d=local_get('/editorial-desk?format=json',token)
 if '_error' in d:return d
 out={'primary_count':len(d.get('primary',[])),'research_count':len(d.get('research',[])),'candidate_counts':d.get('candidate_counts'),'legacy_gate_reasons':d.get('legacy_gate_reasons'),'entries':[]}
 seen=set();num=0;model_previews=[]
 for lane in ('primary','research'):
  for x in d.get(lane,[])[:10]:
   if not isinstance(x,dict):continue
   k=brief_key(x.get('href'))
   if not k or k in seen:continue
   seen.add(k)
   item=dict(lane=lane,event_key=k[0],revision=k[1],kind=x.get('kind'),reason=x.get('reason'),title=sanitize(x.get('title'),160),source_date=sanitize(str(x.get('source_date') or ''),60))
   if num<MAX_BRIEFS:
    query=urllib.parse.urlencode({'id':k[0],'revision':k[1],'format':'json'})
    b=local_get('/editorial-brief?'+query,token);item['brief']=safe_brief(b);num+=1
    if len(model_previews)<3:
     p=local_get('/editorial-model-preview?'+urllib.parse.urlencode({'id':k[0],'revision':k[1]}),token)
     payload=p.get('payload') if isinstance(p,dict) else None
     if isinstance(payload,dict):
      model_previews.append(dict(kind=payload.get('kind'),gate_reason=payload.get('gate_reason'),status=p.get('status'),fields=sorted(payload),source_count=len(payload.get('sources',[])),topic_count=len(payload.get('topics',[])),payload_utf8_bytes=len(json.dumps(payload,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()),external_calls=0))
   out['entries'].append(item)
 out['off_desk_briefs']=[]
 for x in forum_candidates:
  k=x['event_key'],x['revision']
  if k in seen or num>=MAX_BRIEFS:continue
  seen.add(k);num+=1
  b=local_get('/editorial-brief?'+urllib.parse.urlencode({'id':k[0],'revision':k[1],'format':'json'}),token)
  p=local_get('/editorial-model-preview?'+urllib.parse.urlencode({'id':k[0],'revision':k[1]}),token)
  pp=p.get('payload')
  out['off_desk_briefs'].append(dict(event_key=k[0],revision=k[1],brief=safe_brief(b),model_preview_status=p.get('status') or p.get('_error'),model_gate_reason=pp.get('gate_reason') if isinstance(pp,dict) else None))
 out['previews_no_calls']=model_previews
 inv=local_get('/editorial-workspace-v1?section=investigations&format=json',token)
 if '_error' in inv:out['investigations']=inv
 else:
  v=inv.get('investigations')
  out['investigations']=dict(available=isinstance(v,dict),shape=sorted(v) if isinstance(v,dict) else [],local_queue_disabled=not bool(v and v.get('enabled')),owner_mode=True)
 return out
def main():
 if os.geteuid()!=0:raise SystemExit('owner_operator_required')
 now=int(time.time())
 handles,peer_for,classify=resolver(ROOT/'app.py',ROOT/'radar.py',now)
 checked_source(ROOT/'semantic.py',SEMANTIC_SHA)
 report=dict(method='owner_real_funnel_audit_v1',utc_now=now,utc_iso=DAY(now),production_writes=0,external_provider_requests=0,paid_requests=0,publication_ready=False)
 with ro(BACKUP,True) as c:report['backup_0851']=msg_stats(c,SNAPSHOT)
 with ro(ROOT/'data'/'pulse.db') as c:
  report['messages']=msg_stats(c,now)
  report['telegram_public']=public_stage(c,now,handles,peer_for,classify)
  report['external']=ext_stage(c,now)
  report['forum_manual_review']=forum_shortlist(c,now)
 try:
  with ro(ROOT/'data'/'youtube-cache.db') as c:report['youtube']=ext_stage(c,now,True)
 except (sqlite3.Error,OSError,ValueError) as e:report['youtube']={'_error':type(e).__name__}
 try:
  with ro(ROOT/'data'/'editorial-model.sqlite') as c:report['model']=model_stage(c,now)
 except (sqlite3.Error,OSError,ValueError) as e:report['model']={'_error':type(e).__name__}
 # Credential only in memory for existing own loopback read-only endpoints.
 pw=ROOT/'panel.password'
 if pw.is_symlink() or pw.stat().st_size>1024:raise ValueError('panel_auth_unavailable')
 token=pw.read_text().strip()
 report['owner_desk']=desk_audit(token,report['forum_manual_review']['entries'])
 del token
 # Result contains aggregate and public game source pointers/excerpts only.
 raw=(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if len(raw)>300000:raise ValueError('audit_export_cap')
 fd=os.open(REPORT,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 user=pwd.getpwnam('arzpulse-deploy');os.fchown(fd,user.pw_uid,user.pw_gid)
 with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 print(json.dumps(dict(result='REAL_AUDIT_READY',bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),report=str(REPORT),source_snapshot=now,external_provider_requests=0),sort_keys=True))
if __name__=='__main__':
 try:main()
 except Exception as e:print(json.dumps({'result':'STOP','error':type(e).__name__},sort_keys=True));raise SystemExit(1)
