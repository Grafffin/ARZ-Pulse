#!/usr/bin/env python3
"""Minimal local news workflow: evidence batches -> requested checks -> draft.
No HTTP, model, private sources, production DB writes or arbitrary commands.
The same small public-source shelf is used; no new topical classifier.
"""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
from project_real_news_review import project,packet,TG,FORUM
MAX_BATCH_BYTES=6500
MAX_CHECKS=3
def compact(x):
 d={k:x[k] for k in ('lead_id','source_url','source_date','kind')}
 d['source_statement_only']=True
 if x['kind']=='telegram_public_statement':d['excerpt']=x['source_statement_excerpt']
 else:d.update(title=x['title_as_source_label'],server_as_reported=x['reported_server'],facts=x['typed_statements'],result_fields=x['retained_auction_result_fields'])
 return d
def size(v):return len(json.dumps(v,ensure_ascii=False,separators=(',',':')).encode())
def discovery_batches(shelf):
 """All recent already shortlisted leads; historical records remain searchable."""
 rows=[compact(x) for x in shelf['leads'] if x['age_seconds']<=72*3600]
 batches=[];buf=[]
 for row in rows:
  if size(row)>MAX_BATCH_BYTES:raise ValueError('individual lead is too large')
  if len(buf)>=10 or size(buf+[row])>MAX_BATCH_BYTES:
   batches.append(buf);buf=[]
  buf.append(row)
 if buf:batches.append(buf)
 return dict(schema='simple_discovery_v1',as_of=shelf['as_of'],batches=batches,all_recent_leads=len(rows),model_calls=0)
DISCOVERY_PROMPT="""Ты редактор ТОЛЬКО Arizona RP. Вход включает смешанные игровые паблики. Не добавляй события иных игр (даже похожее название, гта, форум, сервер); если принадлежность Arizona не установлена, отметь uncertain и запроси проверку. Для Arizona события опиши сообщение как заявление источника, а связь как гипотезу. Не утверждай виновность, личность или собственность. Для каждого кандидата до 3 проверок: forum_thread (точный известный thread_id), public_game_search (короткая комбинация игровых слов из материала), game_character_search (точный игровой ник и сервер из материала, только публичные игровые события). Не создавай arbitrary URL/команды, не ищи реальную личность. JSON cases, каждый {refs:[точные lead_id],angle,interest:'high|medium|low',project_scope:'arizona|other|uncertain',scope_reason,checks:[{tool,query,server,reason}]}. Не нужно доказывать или публиковать на этом этапе."""
DRAFT_PROMPT="""На основе исходных и дополнительных публичных игровых материалов напиши короткий редакционный черновик: заголовок, лид, содержание, claims с точными source refs, неустановленные сведения, необходимые публичные проверки. Не выдавай сообщения за доказанные события, совпадение суммы/имени за идентичность, не придумывай рекорды, причину наказания, владельца или реальную личность. publication_ready всегда false. Если доказательств мало, сделай условный черновик для проверки."""
def evidence_text(x):
 if x['kind']=='telegram_public_statement':return x['source_statement_excerpt']
 return " ".join([x['title_as_source_label'],x['reported_server'] or '']+[f['value'] for f in x['typed_statements']]+[f.get('game_alias_as_stated','') for f in x['retained_auction_result_fields']])
def tokens(s):return {w for w in re.findall(r'[^\W_]+(?:_[^\W_]+)*',s.casefold(),re.UNICODE) if len(w)>=3}
def alias_scope_seen(x,alias,server):
 if x['kind']=='forum_typed_statement':
  return x['reported_server']==server and any(f.get('game_alias_as_stated','').casefold()==alias.casefold() for f in x['retained_auction_result_fields'])
 # Exact game phrase and server co-occur in a public source; a pointer, no proof.
 body=evidence_text(x).casefold()
 return bool(re.search(r'(?<![\w])'+re.escape(alias.casefold())+r'(?![\w])',body)) and bool(re.search(r'(?<![\w])'+re.escape(server.casefold())+r'(?![\w])',body))
def validate_check(q,chosen_ids,shelf):
 if not isinstance(q,dict) or set(q)!={'tool','query','server','reason'}:raise ValueError('check shape')
 kind=q.get('tool')
 question=q.get('query');server=q.get('server');purpose=q.get('reason')
 if kind not in ('forum_thread','public_game_search','game_character_search'):raise ValueError('unknown check')
 if not isinstance(question,str) or not 1<=len(question)<=100 or any(ord(x)<32 for x in question) or '://' in question:raise ValueError('query')
 if server is not None and (not isinstance(server,str) or not re.fullmatch(r'[A-Za-z0-9 -]{1,40}',server)):raise ValueError('server')
 if not isinstance(purpose,str) or not 1<=len(purpose)<=180:raise ValueError('reason')
 chosen=[x for x in shelf['leads'] if x['lead_id'] in chosen_ids]
 if len(chosen)!=len(set(chosen_ids)):raise ValueError('unknown case')
 if kind=='forum_thread':
  if not re.fullmatch(r'[1-9][0-9]{0,19}',question) or not any(x['kind']=='forum_typed_statement' and x['source_url'].endswith('/'+question+'/') for x in chosen):raise ValueError('unknown forum thread')
 if kind=='public_game_search':
  words=tokens(question);grounded=set().union(*(tokens(evidence_text(x)) for x in chosen))
  if not words or len(words)>8 or len(words&grounded)<min(2,len(words)):raise ValueError('query not grounded in selected public material')
 if kind=='game_character_search':
  if not server or not re.fullmatch(r'[A-Za-z0-9_.-]{1,32}(?: [A-Za-z0-9_.-]{1,32})?',question):raise ValueError('game scope')
  # A game alias and server must co-occur in selected public game evidence.
  # Do not infer who a player is or match to external/private accounts.
  if not any(alias_scope_seen(x,question,server) for x in chosen):raise ValueError('unproved game alias scope')
 return q
def resolve_local(shelf,chosen_ids,checks):
 """Explicit requests only; local read-only data. Gaps stay visible."""
 if not isinstance(checks,list) or len(checks)>MAX_CHECKS:raise ValueError('check cap')
 out=[]
 for q in checks:
  validate_check(q,chosen_ids,shelf)
  kind=q['tool'];key=q['query'].casefold();found=[]
  for x in shelf['leads']:
   if kind=='forum_thread':
    hit=x['kind']=='forum_typed_statement' and x['source_url'].endswith('/'+q['query']+'/')
   elif kind=='game_character_search':
    hit=alias_scope_seen(x,q['query'],q['server'])
   else:
    # Already filtered, authorized public game excerpts or typed forum facts.
    # Substring is search, not fact or identity resolution.
    words=tokens(q['query']);hit=len(words&tokens(evidence_text(x)))>=min(2,len(words))
   if hit:found.append(dict(lead_id=x['lead_id'],source_url=x['source_url'],source_date=x['source_date'],already_in_case=x['lead_id'] in chosen_ids))
  out.append(dict(request=q,method='local_public_snapshot_only',matches=found[:8],truncated=len(found)>8,new_source_count=sum(not x['already_in_case'] for x in found),result='matched_source_not_proof' if found else 'needs_external_check',external_requests=0,verified=False))
 return out
def build_case(shelf,ids,checks):
 pack=packet(shelf,ids)
 return dict(schema='simple_news_case_v1',state='fact_check_requested',source_packet=pack,checks=resolve_local(shelf,ids,checks),model_calls=0,publication_ready=False)
def load_snapshot(path,sha):
 raw=Path(path).read_bytes()
 if not re.fullmatch(r'[a-f0-9]{64}',sha) or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('snapshot SHA')
 return project(json.loads(raw))
def main():
 p=argparse.ArgumentParser();p.add_argument('snapshot');p.add_argument('--sha',required=True);p.add_argument('--demo-space',action='store_true');a=p.parse_args()
 shelf=load_snapshot(a.snapshot,a.sha)
 plan=discovery_batches(shelf)
 if a.demo_space:
  # Owner-audit actual case, manually converted from observed Gemini checks.
  # This is not an automatically generated model tool call.
  ids=['forum:11718610@6','tg:forumnick/23711@1','tg:taynoe_logovo/22690@1']
  checks=[dict(tool='forum_thread',query='11718610',server='Space',reason='Проверить первичную тему / сумму / полномочия автора'),
   dict(tool='public_game_search',query='Аукцион контейнеров',server='Space',reason='Найти дополнительные публичные игровые упоминания'),
   dict(tool='game_character_search',query='Voda_Nety',server='Space',reason='Проверить только public game context заявленного победителя')]
  out=build_case(shelf,ids,checks)
  out['demo_origin']='manual bounded requests on actual source packet, no AI model call'
 else:
  out=dict(schema=plan['schema'],as_of=plan['as_of'],recent_leads=plan['all_recent_leads'],batches=len(plan['batches']),batch_sizes=[len(b) for b in plan['batches']],batch_bytes=[size(b) for b in plan['batches']],model_calls=0)
 print(json.dumps(out,ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':main()
