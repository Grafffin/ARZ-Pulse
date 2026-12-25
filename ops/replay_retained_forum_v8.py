#!/usr/bin/env python3
"""P65 replay only retained forum data from an immutable operator backup.
No service, provider, model, credentials, raw text output, or DB writes.
Legacy coverage classification is replayable; candidate parsing is NOT unless
both old input bodies are actually retained. Hashes are not text.
"""
import argparse,ast,collections,contextlib,hashlib,json,pathlib,sqlite3
APP_SHA='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
SOURCES=frozenset(('forum.3630','forum.3548','forum.1202','forum.1203','forum.1294','forum.1215','forum.3870','forum.1218'))
def functions(app):
 raw=app.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=APP_SHA:raise ValueError('runtime_sha_mismatch')
 tree=ast.parse(raw);names={'forum_closed_content_band','forum_listing_closed'}
 body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FORUM_SUBSTANTIVE_ADMIN' for t in n.targets)]
 if len(body)!=3:raise ValueError('missing_replay_functions')
 scope={};exec(compile(ast.Module(body=body,type_ignores=[]),'reviewed_app_subset','exec'),scope)
 return scope['forum_closed_content_band'],scope['forum_listing_closed']
def replay(c,now,classify,closed,limit=5000):
 if type(now) is not int or now<86400 or type(limit) is not int or not 1<=limit<=5000:raise ValueError('replay_bounds')
 rows=c.execute("""SELECT o.token,o.shape,o.text_hash,o.visible_hash,e.flags,o.thread_id,o.post_id,
 f.crosscheck,f.comparison,d.phase,d.post_id
 FROM knowledge_forum_observations o
 JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
 LEFT JOIN forum_case_reply_observation f ON f.token=o.token
 LEFT JOIN forum_details d ON d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision
 WHERE o.provider='forum_thread' AND o.role='reply_statement' AND o.observed BETWEEN ? AND ?
 AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=e.provider AND r.remote_id=e.remote_id)
 AND o.id=(SELECT max(j.id) FROM knowledge_forum_observations j WHERE j.provider=o.provider AND j.thread_id=o.thread_id AND j.post_id=o.post_id AND j.source_revision=o.source_revision AND j.role=o.role)
 ORDER BY o.observed,o.id LIMIT ?""",(now-86400,now,limit+1)).fetchall()
 all_bands=collections.Counter();pilot_bands=collections.Counter();counts=collections.Counter();hash_pairs=0
 for token,shape,h1,h2,flags,tid,pid,cross,comp,phase,selected in rows[:limit]:
  if not closed(flags):counts['not_closed_complaint']+=1;continue
  counts['closed_reply_observed']+=1
  if phase=='done' and pid==selected:counts['selected_done_reply']+=1
  facts=c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=? LIMIT 129',(token,)).fetchall()
  band='uncertain_representation' if len(facts)>128 else classify(shape,cross,comp,facts)
  all_bands[band]+=1
  refs=[r[0] for r in c.execute("""SELECT DISTINCT r.source_id FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider='forum_thread' AND r.remote_id=? LIMIT 9""",(tid,))]
  if refs and set(refs)<=SOURCES:
   counts['pilot_scope_closed_reply']+=1
   pilot_bands[band]+=1
   if shape=='both' and all(isinstance(h,str) and len(h)==64 for h in (h1,h2)):hash_pairs+=1
 columns={r[1] for r in c.execute('PRAGMA table_info(knowledge_forum_observations)')}
 # This schema intentionally stores only body hashes. If a later schema
 # stores full bodies, do not silently pretend they were inspected.
 retained_columns=sorted(columns & {'text','raw','raw_text','visible','visible_text','text_content','html_content'})
 return dict(method='forum_retained_replay_v1',window_start=now-86400,window_end=now,observed_basis='stored_observation_time_not_publication_time',input_limit=limit,scanned=min(len(rows),limit),truncated=len(rows)>limit,counts=dict(counts),legacy_band_replayed_all=dict(all_bands),legacy_band_replayed_pilot_scope=dict(pilot_bands),pilot_scope_two_hashes=hash_pairs,raw_body_columns_present=len(retained_columns),v8_paired_reparsed=0,v8_reason='raw_visible_bodies_not_retained' if not retained_columns else 'raw_body_schema_requires_explicit_adapter',external_requests=0,model_calls=0,live_database_writes=0,authority_verified=False,publication_ready=False)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=pathlib.Path,required=True);p.add_argument('--app',type=pathlib.Path,required=True);p.add_argument('--now',type=int,required=True);a=p.parse_args()
 db=a.db.resolve()
 if a.db.is_symlink() or not db.is_file() or db.parent.parent!=pathlib.Path('/var/backups/arzpulse-deploy') or not db.parent.name.startswith('forum-v8-pilot-') or db.name!='pulse.db':raise ValueError('use_exact_operator_backup')
 classify,closed=functions(a.app)
 with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro&immutable=1',uri=True)) as c:
  c.execute('PRAGMA query_only=ON')
  print(json.dumps(replay(c,a.now,classify,closed),ensure_ascii=False,sort_keys=True))
if __name__=='__main__':main()
