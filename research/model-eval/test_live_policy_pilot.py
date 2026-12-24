"""Explicit synthetic-only OpenRouter pilot; not included in offline suite."""
from editorial_policy import *
from importlib.machinery import SourceFileLoader
from pathlib import Path
request=SourceFileLoader("run_eval",str(Path(__file__).with_name("run-eval.py"))).load_module().request
from pathlib import Path
import getpass,time,json,datetime
KEY=getpass.getpass('OpenRouter test key (not stored): ')
keydata,code=request('key',KEY)
remaining=keydata.get('data',{}).get('limit_remaining')
if code!=200 or not isinstance(remaining,(int,float)) or remaining<.15:raise SystemExit('cap unavailable or reserve too low')
base=[dict(type='forum_thread',date_precision='unknown',same_origin_group=1),dict(type='forum_reply_reference',date_precision='exact',same_origin_group=2)]
cases=[
 dict(local_event_id='forum:123',revision=1,kind='complaint',reason='no_direct_evidence',verification='needs_review',topics=['инвентарь'],sources=base),
 dict(local_event_id='forum:124',revision=2,kind='auction',reason='ready',verification='same_post_agreement',topics=['бизнес','торги'],sources=[dict(type='forum_result',date_precision='exact',same_origin_group=1),dict(type='forum_reply_reference',date_precision='exact',same_origin_group=1)]),
 dict(local_event_id='forum:125',revision=1,kind='complaint',reason='conflict',verification='conflict',topics=['транспорт'],sources=base)
]
results=[];reserved=0
for case in cases:
 p=build_packet(**case)['payload'];cfg=route(p,reserved)
 if not cfg:continue
 for model in [cfg['model'],'google/gemini-3.8-flash']:
  reserve=reserve_cost(model)
  if reserved+reserve>DAY_CAP:break
  reserved+=reserve
  body=dict(model=model,max_tokens=MAX_OUTPUT,temperature=0,messages=[{'role':'system','content':'Ты сортируешь очередь ручного фактчека. Только предложи приоритет low/normal/high, action строго из required_action, topic из topics (или none), refs — только разрешённые S1/S2. Не меняй доказательства. Верни JSON объект priority,action,topic,refs без другого текста. Максимально коротко.'},{'role':'user','content':json.dumps(p,ensure_ascii=False)}],response_format={'type':'json_object'},reasoning={'effort':'low','exclude':True},provider={'require_parameters':True,'data_collection':'deny','max_price':{**MODELS[model],'request':0}},usage={'include':True})
  start=time.monotonic();j,code=request('chat/completions',KEY,body);u=j.get('usage',{})
  row=dict(fixture=case['kind']+':'+case['reason'],model=model,http=code,seconds=round(time.monotonic()-start,2),cost=u.get('cost'),reservation=reserve)
  try:
   c=j['choices'][0];row['finish_reason']=c.get('finish_reason');r=json.loads(c['message']['content']);row['validated']=validate(p,r)
  except (KeyError,ValueError,TypeError,IndexError):row['rejected']=True
  results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
end,code=request('key',KEY)
report=dict(at=datetime.datetime.now(datetime.timezone.utc).isoformat(),cost=sum(x.get('cost') or 0 for x in results),reservation=reserved,results=results,limit_remaining=end.get('data',{}).get('limit_remaining'))
Path('/tmp/arzpulse-model-policy-pilot.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('done',report['cost'],flush=True)
