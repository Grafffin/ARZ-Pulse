"""Read-only, bounded actual forum evidence gaps and priority worklist.
No provider request or mutation; missing is not proof of denial/deletion.
"""
import collections,re
ID=re.compile(r"[1-9][0-9]{0,19}")
def _post(root,pid):return root+"post-"+pid if isinstance(pid,str) and ID.fullmatch(pid) else None
def read_forum_worklist(app,c,now,*,limit=200):
 if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
 if type(now) is not int or now<1 or type(limit) is not int or not 1<=limit<=300:raise ValueError("bounded_worklist")
 sources=sorted(k for k,v in app.EXT_FORUM_CONFIG.items() if isinstance(k,str) and isinstance(v,dict) and v.get("kind")=="complaint")
 if not sources or len(sources)>500:return dict(schema="forum_observed_worklist.v1",examined=0,listing_states={},operation_counts={},reply_content_bands={},rows=[],sample_complete=False,scan_limit_reached=False,main_stream_writes=0,publication_ready=False)
 marks=",".join("?" for _ in sources)
 rows=c.execute(f"""SELECT d.thread_id,d.source_id,d.provider,d.revision,d.status,d.phase,d.due,d.original_id,d.post_id,d.updated,
 e.url,v.revision,v.verification
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
 LEFT JOIN editorial_events v ON v.event_id='forum:'||d.thread_id
 WHERE d.source_id IN ({marks}) AND e.url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/'
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)
 ORDER BY CASE WHEN d.status='Закрыта' OR d.status LIKE 'Закрыта · %' THEN 0 ELSE 1 END,d.due,d.thread_id LIMIT ?""",(*sources,limit+1)).fetchall()
 bounded=len(rows)>limit;counts=collections.Counter();states=collections.Counter();content_bands=collections.Counter();work=[]
 def observed(provider,tid,rev,pid,role):
  if not pid:return (None,None)
  row=c.execute("""SELECT o.token,o.shape,f.crosscheck,f.comparison FROM knowledge_forum_observations o
   LEFT JOIN forum_case_reply_observation f ON f.token=o.token
   WHERE o.provider=? AND o.thread_id=? AND o.source_revision=? AND o.post_id=? AND o.role=?
   ORDER BY o.id DESC LIMIT 1""",(provider,tid,rev,pid,role)).fetchone()
  if not row:return (None,None)
  if role!='reply_statement':return row[1],None
  facts=c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=? LIMIT 129',(row[0],)).fetchall()
  band='uncertain_representation' if len(facts)>128 else app.forum_closed_content_band(row[1],row[2],row[3],facts)
  return row[1],band
 for tid,sid,provider,rev,status,phase,due,orig,post,updated,url,event_rev,verification in rows[:limit]:
  config=app.EXT_FORUM_CONFIG.get(sid,{})
  if config.get("kind")!="complaint" or not isinstance(tid,str) or not ID.fullmatch(tid) or type(rev) is not int or rev<1:continue
  closed=isinstance(status,str) and (status=="Закрыта" or status.startswith("Закрыта · "))
  opened=isinstance(status,str) and (status=="Открыта" or status.startswith("Открыта · "))
  state="closed" if closed else "open" if opened else "unknown";states[state]+=1
  root="https://forum.arizona-rp.com/threads/"+tid+"/"
  orig_url=_post(root,orig);post_url=_post(root,post)
  pending=c.execute("SELECT 1 FROM forum_listing_versions WHERE thread_id=? AND pending_since>0",(tid,)).fetchone()
  dirty=c.execute("SELECT 1 FROM editorial_dirty WHERE event_id=?",("forum:"+tid,)).fetchone()
  original_shape,_=observed(provider,tid,rev,orig if orig_url else None,"original_statement")
  reply_shape,reply_band=observed(provider,tid,rev,post if post_url and post!=orig else None,"reply_statement")
  if closed and phase=="done" and not pending and not dirty:content_bands[reply_band or "reply_not_observed"]+=1
  operation=None;target=None;reason=None
  if pending or dirty:
   operation="reconcile_current_listing";reason="awaiting_current_revision"
  elif original_shape!="both":
   operation="read_exact_original" if orig_url else "resolve_original_id";target=orig_url or root;reason="original_not_observed" if original_shape is None else "original_representation_incomplete"
  elif closed and (reply_shape!="both" or post==orig or phase!="done"):
   operation="read_exact_reply" if post_url and post!=orig else "resolve_reply_id";target=post_url if post_url and post!=orig else root;reason="reply_not_observed" if reply_shape is None else "reply_check_pending" if phase!="done" else "reply_representation_incomplete"
  elif closed and reply_band in ("explicit_disposition_statement","substantive_administrative_statement"):
   operation="verify_decision_authority";target=post_url;reason="role_or_execution_unverified"
  elif closed:
   operation="review_current_reply";target=post_url
   reason={"formal_closure_only":"reply_formal_closure_only","literal_context_only":"reply_context_without_disposition",
     "uncertain_representation":"reply_status_or_representation_uncertain"}.get(reply_band,"decision_vocabulary_unresolved")
  if operation is None:counts["no_priority_action"]+=1;continue
  counts[operation]+=1
  priority=0 if closed and operation in ("read_exact_original","resolve_original_id","read_exact_reply","resolve_reply_id","review_current_reply") else 1 if closed else 2 if not opened else 3
  # The collector's own due time is informational. This read does not alter it.
  work.append(dict(case_key="forum:"+tid,source_revision=rev,case_revision=event_rev if type(event_rev) is int and event_rev>0 and verification!="unavailable" and not dirty and not pending else None,
   status=state,priority=priority,operation=operation,reason=reason,target=target,collector_phase=phase,collector_due=due if type(due) is int and due>0 else None,source_scope_label=config.get("server"),automatic_external_execution=False,publication_ready=False))
 work.sort(key=lambda x:(x["priority"],x["collector_due"] if x["collector_due"] is not None else 10**18,x["case_key"]))
 return dict(schema="forum_observed_worklist.v1",examined=sum(states.values()),listing_states=dict(states),operation_counts=dict(counts),reply_content_bands=dict(content_bands),rows=work[:50],sample_complete=False,scan_limit_reached=bounded,main_stream_writes=0,publication_ready=False)
