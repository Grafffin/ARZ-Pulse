#!/usr/bin/env python3
"""Historical typed-field replay, using actual retained public pilot metadata.
Does NOT reconstruct source texts, query ArizonaAI, or assert current news.
"""
import ast,hashlib,json,pathlib,re
EXPECTED='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
def read_function(path):
 raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError('unexpected_app_sha')
 fn=[n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name=='external_auction_verdict']
 if len(fn)!=1:raise ValueError('verdict_missing')
 scope={};exec(compile(ast.Module(body=fn,type_ignores=[]),'exact_retained_app','exec'),scope)
 return scope['external_auction_verdict']
def candidate_tuple(item):
 name=item.get('winner') or ''
 display=item.get('price_display') or ''
 match=re.fullmatch(r'([1-9][0-9. ]{0,24})(?:\s*(SA\$|VC\$|\$|AZ Coins))?',display)
 amount=re.sub(r'[. ]','',match[1]) if match else ''
 currency=(match[2] or '').replace('AZ Coins','AZ') if match else ''
 return name,amount,currency
def replay(root):
 verdict=read_function(root/'app.py')
 f=json.loads((root/'research/drake-forum-pilot-2026-12-23.json').read_text())
 a=json.loads((root/'research/drake-auction-search-pilot-2026-12-23.json').read_text())
 results={str(x['thread_id']):x for x in a['merged_search_results']}
 tested=[]
 for t in a['tests']:
  tid=str(t['thread_id']);c=results[tid];last=t['last']
  # Only the observed missing-direct-field case, never reconstruct raw body.
  if not (last['signature_only_pattern'] and not last['has_completion_phrase'] and last['winner_if_explicit'] is None and last['price_if_explicit'] is None):continue
  tested.append(dict(thread_id=tid,source_url=c['source_url'],indexed_winner=bool(c['winner']),indexed_price=bool(c['price_display']),direct_completion=False,signature_only=True,verdict=verdict(candidate_tuple(c),('','',''),t['closed']),human_verified=False))
 h=f['auction_test_thread'];tid=str(h['id']);c=results[tid]
 if h['last_post_body_status'].startswith('signature_only'):
  tested.append(dict(thread_id=tid,source_url=c['source_url'],indexed_winner=bool(c['winner']),indexed_price=bool(c['price_display']),direct_completion=False,signature_only=True,verdict=verdict(candidate_tuple(c),('','',''),h['closed']),human_verified=bool(h['winner_verified'])))
 return dict(method='archived_real_auction_field_replay_v1',source_archive='2026-12-23',tested=len(tested),body_missing=sum(t['verdict']=='body_missing' for t in tested),verified_manually=sum(t['human_verified'] for t in tested),rows=tested,provider_requests=0,model_calls=0,raw_body_reconstructed=False,publication_ready=False)
if __name__=='__main__':print(json.dumps(replay(pathlib.Path.cwd()),ensure_ascii=False,indent=2))
