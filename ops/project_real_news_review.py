#!/usr/bin/env python3
"""Project a verified owner audit snapshot into research leads, not published news.
No provider, model, secrets, production DB or classifier changes. Never merge
distinct source observations automatically. Intended for an offline owner desk.
"""
import argparse, collections, datetime, hashlib, json, re, sys
from pathlib import Path
TG=re.compile(r'https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}')
FORUM=re.compile(r'https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/(?:post-([1-9][0-9]{0,19}))?')
KINDS={'auction_stake_mentioned','game_amount_mentioned','outcome_phrase_mentioned','penalty_duration_mentioned','administrative_statement_mentioned','rule_reference_mentioned','game_mechanic_mentioned','auction_start_bid_mentioned','auction_step_mentioned'}
ROLES={'original_statement','reply_statement','auction_result_statement'}
def text(v,cap):
 if not isinstance(v,str) or not v.strip() or len(v)>cap or any(ord(x)<32 and x not in '\t\n' for x in v):raise ValueError('text')
 return v
def integer(v,lo,hi):
 if type(v) is not int or not lo<=v<=hi:raise ValueError('int')
 return v
def ts(v):
 if not isinstance(v,str):raise ValueError('date')
 d=datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
 if d.tzinfo is None:raise ValueError('timezone')
 return int(d.timestamp())
def date(v):return datetime.datetime.fromtimestamp(v,datetime.timezone.utc).isoformat()
def project(snapshot):
 if not isinstance(snapshot,dict) or snapshot.get('method')!='owner_real_funnel_audit_v1' or snapshot.get('publication_ready') is not False or snapshot.get('production_writes')!=0 or snapshot.get('external_provider_requests')!=0:raise ValueError('snapshot_provenance')
 now=integer(snapshot.get('utc_now'),1,4102444800)
 tg=snapshot['telegram_public'];sample=tg['review_sample'];fm=snapshot['forum_manual_review'];desk=snapshot['owner_desk']
 if sample.get('public_only') is not True or sample.get('window_hours')!=72 or len(tg['shortlist'])>24 or len(fm['entries'])>20:raise ValueError('bounded_public_sample')
 if sample.get('selected')!=len(tg['shortlist']):raise ValueError('sample_count')
 visible={};briefs={}
 for d in desk['entries']:
  if d.get('lane') in ('primary','research') and isinstance(d.get('event_key'),str) and type(d.get('revision')) is int:
   visible[(d['event_key'],d['revision'])]=d['lane']
   if isinstance(d.get('brief'),dict):briefs[(d['event_key'],d['revision'])]=d['brief']
 leads=[];seen=set();wrong=collections.Counter()
 for x in tg['shortlist']:
  try:
   u=x['url']
   if not isinstance(u,str) or not TG.fullmatch(u) or x.get('source_kind')!='verified_public_broadcast' or x.get('not_verified') is not True:raise ValueError('public_scope')
   t=integer(x['published_ts'],now-72*3600,now);rev=integer(x['stored_revision'],1,2**31-1)
   excerpt=text(x['source_statement_excerpt'],340)
   tags=x['topics']
   if not isinstance(tags,list) or not 1<=len(tags)<=10 or not all(isinstance(y,str) and 1<=len(y)<=40 for y in tags):raise ValueError('topics')
   key=('telegram',u,rev)
   if key in seen:raise ValueError('duplicate')
   seen.add(key)
   leads.append(dict(lead_id=f'tg:{u.removeprefix("https://t.me/")}@{rev}',kind='telegram_public_statement',source_url=u,source_date=date(t),snapshot_revision=rev,source_statement_excerpt=excerpt,topics=tags,age_seconds=now-t,radar_grouped=x.get('radar_grouped') is True,editorial_exact_pointer=x.get('editorial_exact_pointer') is True,radar_score=x.get('radar_score') if type(x.get('radar_score')) is int else None,source_statement_only=True,scope_verified=False,publication_ready=False))
  except (KeyError,ValueError,TypeError):wrong['telegram_invalid']+=1
 for x in fm['entries']:
  try:
   u=x['source_url'];m=FORUM.fullmatch(u) if isinstance(u,str) else None
   if not m or m.group(2) is not None or x.get('event_key')!='forum:'+m.group(1):raise ValueError('forum_reference')
   rev=integer(x['revision'],1,2**31-1);observed=integer(x['observed_at'],1,now)
   label=text(x['title_as_source_label'],160);scope=x['server_not_verified'];scope=text(scope,80) if scope else None
   statements=[]
   for f in x['typed_statements'][:12]:
    if not isinstance(f,dict) or f.get('kind') not in KINDS or f.get('role') not in ROLES:continue
    p=FORUM.fullmatch(f.get('url',''))
    if not p or p.group(1)!=m.group(1) or p.group(2) is None:continue
    t=ts(f.get('source_date'))
    if not 1<=t<=now:continue
    statement=dict(source_url=f['url'],source_date=date(t),kind=f['kind'],role=f['role'],value=text(f['value'],100))
    if statement not in statements:statements.append(statement)
   if not statements:raise ValueError('no_typed_statement')
   key=('forum',m.group(1),rev)
   if key in seen:raise ValueError('duplicate')
   seen.add(key)
   latest=max(ts(f['source_date']) for f in statements)
   auction_fields=[]
   brief=briefs.get((x['event_key'],rev),{})
   observed_posts={(f['source_url'],f['source_date']) for f in statements}
   for v in brief.get('auction_source_statements',[])[:4]:
    try:
     if (v['source_url'],date(ts(v['source_date']))) not in observed_posts:continue
     amount=v['amount'];alias=v['game_alias_as_stated'];currency=v['currency']
     if not isinstance(amount,str) or not re.fullmatch(r'[0-9]{1,20}',amount) or not isinstance(alias,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,32}',alias) or currency not in (None,'SA$','VC$','$'):continue
     auction_fields.append(dict(source_url=v['source_url'],source_date=date(ts(v['source_date'])),amount_as_stated=amount,game_alias_as_stated=alias,currency_as_stated=currency,authority_verified=False))
    except (KeyError,ValueError,TypeError):continue
   leads.append(dict(lead_id=f'forum:{m.group(1)}@{rev}',kind='forum_typed_statement',source_url=u,snapshot_revision=rev,observed_at=date(observed),source_date=date(latest),age_seconds=now-latest,title_as_source_label=label,reported_server=scope,scope_verified=False,typed_statements=statements,retained_auction_result_fields=auction_fields,desk_lane=visible.get((x['event_key'],rev)),verification_code=text(x['verification'],50),source_statement_only=True,publication_ready=False))
  except (KeyError,ValueError,TypeError,AttributeError):wrong['forum_invalid']+=1
 counts=collections.Counter(x['kind'] for x in leads)
 return dict(schema='source_research_shelf_v1',as_of=date(now),mode='owner_audit_snapshot_only',projection_limited=True,review_sample_public=sample['scanned'],review_sample_topic_candidates=sample['topic_candidates'],counts=dict(counts),rejections=dict(wrong),leads=leads,provider_requests=0,model_calls=0,production_writes=0,publication_ready=False)
def summary(shelf):
 leads=shelf['leads'];tg=[x for x in leads if x['kind']=='telegram_public_statement'];forum=[x for x in leads if x['kind']=='forum_typed_statement']
 return dict(schema=shelf['schema'],as_of=shelf['as_of'],counts=shelf['counts'],rejections=shelf['rejections'],tg_grouped=sum(x['radar_grouped'] for x in tg),tg_bound=sum(x['editorial_exact_pointer'] for x in tg),forum_current_72h=sum(x['age_seconds']<=72*3600 for x in forum),forum_historical=sum(x['age_seconds']>72*3600 for x in forum),forum_visible=sum(x['desk_lane'] is not None for x in forum),publication_ready=False,provider_requests=0,model_calls=0)
def packet(shelf,ids):
 # Explicit selections only; not an inferred link or new event identity.
 if not isinstance(ids,list) or not 1<=len(ids)<=6 or len(set(ids))!=len(ids):raise ValueError('selection')
 by={x['lead_id']:x for x in shelf['leads']}
 if not all(x in by for x in ids):raise ValueError('source_missing')
 chosen=[]
 for i,k in enumerate(ids,1):
  x=by[k]
  row=dict(ref=f'S{i}',lead_id=k,source_url=x['source_url'],source_date=x['source_date'],source_type=x['kind'],snapshot_revision=x['snapshot_revision'],scope_verified=False)
  if x['kind']=='telegram_public_statement':row['retained_public_excerpt']=x['source_statement_excerpt']
  else:row.update(title_as_source_label=x['title_as_source_label'],reported_server=x['reported_server'],typed_statements=x['typed_statements'],retained_auction_result_fields=x['retained_auction_result_fields'])
  chosen.append(row)
 out=dict(schema='candidate_research_packet_v1',as_of=shelf['as_of'],selection='explicit_editor_selection_not_identity',sources=chosen,relation='unverified',independent_confirmation=False,publication_ready=False,model_calls=0)
 if len(json.dumps(out,ensure_ascii=False).encode())>6000:raise ValueError('packet_byte_cap')
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);p.add_argument('--expected-sha256',required=True);p.add_argument('--summary',action='store_true');p.add_argument('--select',nargs='+');a=p.parse_args()
 if a.snapshot.stat().st_size>200000:raise SystemExit('snapshot cap')
 raw=a.snapshot.read_bytes()
 if not re.fullmatch(r'[a-f0-9]{64}',a.expected_sha256) or hashlib.sha256(raw).hexdigest()!=a.expected_sha256:raise SystemExit('snapshot SHA mismatch')
 shelf=project(json.loads(raw))
 result=packet(shelf,a.select) if a.select else summary(shelf) if a.summary else shelf
 print(json.dumps(result,ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':main()
