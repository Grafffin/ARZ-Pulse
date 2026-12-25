#!/usr/bin/env python3
"""One-shot SIMPLE-newsflow pilot, only owner-approved public audit snapshot.
No live database or service mutation, no autonomous external retrieval.
"""
import argparse,hashlib,json,os,re,stat,sys,time,urllib.request
from decimal import Decimal,ROUND_CEILING
from pathlib import Path
from project_real_news_review import project
from simple_newsflow_v2 import compact,discovery_batches,validate_check,build_case,DISCOVERY_PROMPT,DRAFT_PROMPT
MODEL='deepseek/deepseek-v4.1-flash-1214'
CANONICAL={MODEL,'deepseek/deepseek-v4.1-flash-20261214'}
CAP=100000
PRICE={'prompt':Decimal('.05'),'completion':Decimal('.60')}
STAGES={'discovery':dict(reserve=6200,inbound=28000,bytes=22000,outbound=8000),'draft':dict(reserve=3500,inbound=22000,bytes=16500,outbound=4000)}
SNAP=Path('/home/arzpulse-deploy/arz-news-audit-2026-12-25-0900.json')
SNAP_SHA='2541c74279ca81ba1453dc5881e6735b15ebf5043d7e6878651259f560a9f560'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
def dumps(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def tokcost(v):
 d=Decimal(str(v))
 if not d.is_finite() or d<0:raise ValueError('invalid cost')
 return int((d*1000000).to_integral_value(rounding=ROUND_CEILING))
def clean_text(x,n):return isinstance(x,str) and 0<len(x)<=n and not any(ord(y)<32 and y not in '\n\t' for y in x)
def obj(props):return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def arr(item):return {'type':'array','items':item}
STR={'type':'string'}
def enum(*v):return {'type':'string','enum':list(v)}
def output_schema(stage,data):
 if stage=='discovery':
  refs={'type':'string','enum':[x['lead_id'] for x in data['sources']]}
  check=obj({'tool':enum('forum_thread','public_game_search','game_character_search'),'query':STR,'server':{'type':['string','null']},'reason':STR})
  return obj({'cases':arr(obj({'refs':arr(refs),'angle':STR,'interest':enum('high','medium','low'),'project_scope':enum('arizona','other','uncertain'),'scope_reason':STR,'checks':arr(check)}))})
 refmap={x['ref']:x['lead_id'] for x in data['source_packet']['sources']}
 refmap.update({x['ref']:x['lead_id'] for x in data['additional_sources']})
 return obj({'title':STR,'lead':STR,'body':STR,'claims':arr(obj({'refs':arr({'type':'string','enum':list(refmap)}),'status':enum('source_claim','typed_mention','unknown'),'statement':STR})),'unknowns':arr(STR),'publication_ready':{'type':'boolean','enum':[False]}})
def req_body(stage,data):
 st=STAGES[stage]
 prompt=DISCOVERY_PROMPT if stage=='discovery' else DRAFT_PROMPT.replace('короткий редакционный черновик','детальный редакционный черновик из 2–4 абзацев')+" Ответ только в JSON: {title,lead,body,claims:[{refs:[короткие ref S1,S2 или X1 из данного пакета],status:'source_claim|typed_mention|unknown',statement}],unknowns:[строки],publication_ready:false}. Не добавляй слово «рекорд» без исторического сравнения. Заголовок до 160 символов, лид до 600, текст до 3800 символов; укажи важные детали и степень уверенности по каждому утверждению. Укажи, что локальная проверка не нашла нового источника, если так."
 if stage=='discovery':prompt+=' Максимум 8 разных содержательных событий; другие проекты не выбирай для черновика. Проверки используют слова из выбранного материала (не обязательно подряд) или точный игровой псевдоним и сервер, указанные в одном источнике. Если не уверен в проекте, project_scope=uncertain.'
 msg=[{'role':'system','content':prompt},{'role':'user','content':dumps(data)}]
 schema=output_schema(stage,data)
 if len(dumps(msg).encode())>st['bytes'] or len(dumps({'messages':msg,'schema':schema}).encode())>st['inbound']-1500:raise ValueError('input bytes')
 if PRICE['prompt']*st['inbound']+PRICE['completion']*st['outbound']>st['reserve']:raise ValueError('reserve bound')
 return dict(model=MODEL,messages=msg,temperature=0,max_tokens=st['outbound'],reasoning={'effort':'low','exclude':True},provider=dict(data_collection='deny',require_parameters=True,allow_fallbacks=False,max_price={'prompt':float(PRICE['prompt']),'completion':float(PRICE['completion']),'request':0}),response_format={'type':'json_schema','json_schema':{'name':'arz_'+stage,'strict':True,'schema':schema}},usage={'include':True})
def read_json(opener,req,limit=2000000,timeout=60,headers=None):
 with opener.open(req,timeout=timeout) as r:
  if headers:headers(r)
  raw=r.read(limit+1)
  if len(raw)>limit:raise ValueError('response cap')
 return json.loads(raw,parse_float=Decimal)
def verify_shelf():
 raw=SNAP.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SNAP_SHA:raise ValueError('snapshot SHA')
 return project(json.loads(raw))
def preflight(opener):
 j=read_json(opener,urllib.request.Request('http://127.0.0.1:8788/healthz/editorial-model'),limit=128000,timeout=8)
 b=j.get('model',{}).get('global_budget',{})
 if b.get('blocked') is not False or type(b.get('available_micro')) is not int or b['available_micro']<CAP:raise ValueError('global budget')
 x=read_json(opener,urllib.request.Request('https://openrouter.ai/api/v1/models'),limit=8000000)
 row=next((x for x in x.get('data',[]) if x.get('id')==MODEL),None)
 if not row:raise ValueError('model unavailable')
 if 'structured_outputs' not in row.get('supported_parameters',[]):raise ValueError('strict output unavailable')
 p=row['pricing']
 if any(Decimal(str(p[k]))*1000000>PRICE[k] for k in PRICE) or Decimal(str(p.get('request',0)))!=0:raise ValueError('price above cap')
 fd=os.open('/opt/arzpulse/data/openrouter-api.key',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_mode&0o077 or s.st_size>256:raise ValueError('key permissions')
  key=os.read(fd,257).decode('ascii').strip()
 finally:os.close(fd)
 if not re.fullmatch(r'sk-or-v1-[A-Za-z0-9_-]{20,220}',key):raise ValueError('key invalid')
 return key,b['available_micro']
def validate_discovery(a,shelf,recent):
 if not isinstance(a,dict) or set(a)!={'cases'} or not isinstance(a['cases'],list) or len(a['cases'])>8:raise ValueError('discovery schema')
 by={x['lead_id']:x for x in recent};out=[];seen=set()
 for c in a['cases']:
  if not isinstance(c,dict) or set(c)!={'refs','angle','interest','checks','project_scope','scope_reason'} or c['interest'] not in ('high','medium','low') or c['project_scope'] not in ('arizona','other','uncertain') or not clean_text(c['scope_reason'],180) or not clean_text(c['angle'],180):raise ValueError('case shape')
  refs=c['refs']
  if not isinstance(refs,list) or not 1<=len(refs)<=6 or not all(isinstance(x,str) and x in by for x in refs) or len(set(refs))!=len(refs):raise ValueError('case refs')
  ident=tuple(sorted(refs))
  if ident in seen:raise ValueError('case duplicate')
  seen.add(ident)
  if not isinstance(c['checks'],list) or len(c['checks'])>3:raise ValueError('checks shape')
  # Retain valid leads even when model suggested a bad lookup, but never run it.
  ok=[];rejected=[]
  for q in c['checks']:
   try:validate_check(q,refs,shelf);ok.append(q)
   except (ValueError,TypeError,KeyError) as ex:rejected.append(str(ex)[:100])
  out.append(dict(refs=refs,angle=c['angle'],interest=c['interest'],project_scope=c['project_scope'],scope_reason=c['scope_reason'],checks=ok,rejected_check_count=len(rejected),rejection_reasons=rejected))
 return out
def validate_draft(a,refmap,typed_refs=frozenset()):
 if not isinstance(a,dict) or set(a)!={'title','lead','body','claims','unknowns','publication_ready'} or a['publication_ready'] is not False:raise ValueError('draft shape')
 if not clean_text(a['title'],160) or not clean_text(a['lead'],600) or not clean_text(a['body'],4000):raise ValueError('draft text')
 if not isinstance(a['claims'],list) or not 1<=len(a['claims'])<=12 or not isinstance(a['unknowns'],list) or not 1<=len(a['unknowns'])<=20 or not all(clean_text(x,200) for x in a['unknowns']):raise ValueError('claims or unknowns')
 for c in a['claims']:
  if not isinstance(c,dict) or set(c)!={'refs','status','statement'} or c['status'] not in ('source_claim','typed_mention','unknown') or not clean_text(c['statement'],300):raise ValueError('claim shape')
  refs=c['refs']
  if not isinstance(refs,list) or not 1<=len(refs)<=6 or not all(isinstance(x,str) and x in refmap for x in refs) or len(set(refs))!=len(refs):raise ValueError('claim refs')
  if c['status']=='typed_mention' and not all(x in typed_refs for x in refs):raise ValueError('typed claim source mismatch')
  c['refs']=[refmap[x] for x in refs]
 return a
def preview():
 shelf=verify_shelf();batches=discovery_batches(shelf)['batches'];recent=[{k:v for k,v in x.items() if k!='source_statement_only'} for b in batches for x in b]
 body=req_body('discovery',{'sources':recent,'all_source_statements_only':True,'publication_ready':False})
 print(dumps(dict(result='PREVIEW_OK',recent=len(recent),bytes=len(dumps(body['messages']).encode()),cap_micro=CAP,model=MODEL,calls=0,production_writes=0)))
 return shelf,recent
def run():
 shelf,recent=preview();opener=urllib.request.build_opener(NoRedirect());key,available=preflight(opener)
 root=Path('/root/arz-simple-newsflow-2026-12-25-mass-v2');root.mkdir(mode=0o700)
 report=dict(method='simple_newsflow_mass_trial_v1',snapshot_sha256=SNAP_SHA,cap_micro=CAP,available_before_micro=available,reserved_micro=0,charged_micro=0,unsettled_micro=0,runs=[],publication_ready=False,production_writes=0,status='running',started=int(time.time()))
 def persist():
  tmp=root/'report.tmp';dest=root/'report.json'
  with tmp.open('w',encoding='utf-8') as f:
   os.chmod(tmp,0o600);f.write(dumps(report));f.flush();os.fsync(f.fileno())
  os.replace(tmp,dest)
 def call(stage,data):
  st=STAGES[stage];res=st['reserve']
  if report['reserved_micro']+res>CAP:raise ValueError('total cap')
  body=req_body(stage,data);raw=dumps(body).encode();rec=dict(stage=stage,model=MODEL,reserved_micro=res,state='reserved',payload_sha256=hashlib.sha256(raw).hexdigest(),message_bytes=len(dumps(body['messages']).encode()))
  report['reserved_micro']+=res;report['unsettled_micro']+=res;report['runs'].append(rec);persist()
  print(dumps(dict(progress='REQUEST_STARTED',stage=stage,reserved_micro=report['reserved_micro'])),flush=True)
  def hdr(r):
   rec['http_status']=r.status;gen=r.headers.get('X-Generation-Id','')
   if re.fullmatch(r'gen-[A-Za-z0-9_-]{8,120}',gen):rec['generation_id']=gen
   persist();print(dumps(dict(progress='RESPONSE_HEADERS_RECEIVED',stage=stage,http_status=r.status)),flush=True)
  try:
   req=urllib.request.Request('https://openrouter.ai/api/v1/chat/completions',data=raw,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
   j=read_json(opener,req,limit=256000,timeout=60,headers=hdr);u=j['usage'];charge=tokcost(u['cost'])
   rec['charged_micro']=charge;rec['usage']={k:u[k] for k in ('prompt_tokens','completion_tokens','total_tokens') if type(u.get(k)) is int}
   report['charged_micro']+=charge;report['unsettled_micro']-=res
   gen=j.get('id','')
   if isinstance(gen,str) and re.fullmatch(r'gen-[A-Za-z0-9_-]{8,120}',gen):rec['generation_id']=gen
   if charge>res or report['charged_micro']>CAP or not (0<=u['prompt_tokens']<=st['inbound'] and 0<=u['completion_tokens']<=st['outbound']):rec['state']='budget_overrun_stop';raise ValueError('cost cap')
   if j.get('model') not in CANONICAL:rec['state']='unexpected_model_stop';raise ValueError('model mismatch')
   choice=j['choices'][0];rec['finish_reason']=str(choice['finish_reason'])[:40]
   if choice['finish_reason']!='stop':rec['state']='incomplete_stop';raise ValueError('incomplete')
   a=json.loads(choice['message']['content']);rec['state']='settled_json';rec['parsed_shape']={k:type(a[k]).__name__ for k in a if isinstance(k,str) and len(k)<=40} if isinstance(a,dict) else {'type':type(a).__name__};persist();return a
  except BaseException:
   if rec['state']=='reserved':rec['state']='unknown_stop'
   persist();raise
 try:
  raw=call('discovery',{'sources':recent,'all_source_statements_only':True,'publication_ready':False})
  cases=validate_discovery(raw,shelf,recent);report['discovery_cases']=cases;report['runs'][-1]['state']='valid_schema';persist()
  ranked=[x for band in ('high','medium') for x in cases if x['interest']==band and x['project_scope']=='arizona'][:8]
  report['drafts']=[];report['skipped_cases']=[]
  if not ranked:report['status']='no_candidate'
  else:
   for high in ranked:
    try:
     case=build_case(shelf,high['refs'],high['checks'])
     more=[]
     for check in case['checks']:
      for m in check['matches']:
       if not m['already_in_case'] and m['lead_id'] not in more:more.append(m['lead_id'])
     by={x['lead_id']:x for x in shelf['leads']}
     extra=[dict(ref=f'X{i+1}',**compact(by[k])) for i,k in enumerate(more[:5])]
     data=dict(proposed_angle=high['angle'],source_packet=case['source_packet'],local_check_results=case['checks'],additional_sources=extra,missing_external_verification=True,publication_ready=False)
     req_body('draft',data)
    except (ValueError,TypeError,KeyError) as e:
     report['skipped_cases'].append(dict(refs=high['refs'],reason=type(e).__name__));persist();continue
    rec=dict(refs=high['refs'],interest=high['interest'],case=case,extra_source_refs=[x['lead_id'] for x in extra],state='await_model_draft',publication_ready=False)
    report['drafts'].append(rec);persist()
    ans=call('draft',data)
    refmap={x['ref']:x['lead_id'] for x in case['source_packet']['sources']}
    refmap.update({x['ref']:x['lead_id'] for x in extra})
    typed_refs={x['ref'] for x in case['source_packet']['sources'] if x['source_type']=='forum_typed_statement'}|{x['ref'] for x in extra if x['kind']=='forum_typed_statement'}
    rec['draft']=validate_draft(ans,refmap,typed_refs);rec['state']='draft_for_manual_qa';report['runs'][-1]['state']='valid_schema';persist()
   report['status']='drafts_for_manual_qa' if any(x['state']=='draft_for_manual_qa' for x in report['drafts']) else 'no_draft'
 except KeyboardInterrupt: report['status']='interrupted'
 except Exception as e:report['status']='stopped';report['stop_class']=type(e).__name__
 finally:
  report['ended']=int(time.time());persist()
  data=dumps(report).encode();dest=Path('/home/arzpulse-deploy/arz-simple-newsflow-mass-v2-2026-12-25.json')
  fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
  import pwd
  user=pwd.getpwnam('arzpulse-deploy')
  with os.fdopen(fd,'wb') as f:
   os.fchown(f.fileno(),user.pw_uid,user.pw_gid);f.write(data);f.flush();os.fsync(f.fileno())
  print(dumps(dict(result='SIMPLE_NEWSFLOW_REPORT',status=report['status'],runs=len(report['runs']),reserved_micro=report['reserved_micro'],charged_micro=report['charged_micro'],unsettled_micro=report['unsettled_micro'],sha256=hashlib.sha256(data).hexdigest())))
if __name__=='__main__':
 if sys.argv[1:]==['--preview']:preview()
 elif sys.argv[1:]==['--apply-once']:
  try:run()
  except Exception as e:print(dumps(dict(result='STOP',error_class=type(e).__name__)));sys.exit(1)
 else:raise SystemExit('Use --preview or --apply-once')
