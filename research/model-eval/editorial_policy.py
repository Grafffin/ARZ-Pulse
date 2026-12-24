"""Candidate model interface for ARZ Pulse (not production-enabled).

Use an opaque, minimal packet produced by deterministic proof gates. The model
may prioritize review; it cannot change verification, create evidence, merge
events, or publish. No titles/body/URLs/accounts/media in the cloud payload.
"""
from __future__ import annotations
import json,re
KINDS={'auction','complaint','official_update','secondary_change'}
VERIFICATION={'needs_review','reply_available','same_post_agreement','conflict','official_reference','secondary_reference','unavailable'}
REASONS={'ready','dismissed','conflict','unavailable','dirty','secondary_only','no_direct_evidence','stale_or_other','scope_unconfirmed','official_title_date_only','basis_missing_or_invalid','outside_window'}
TOPICS={'отель','бизнес','недвижимость','семьи','транспорт','экономика','премиум','инвентарь','торги','правила','обновления','технические работы','события'}
SOURCE_TYPES={'forum_thread','forum_candidate','forum_result','official_help','arzhub_changes','forum_reply_reference','manual_observation','public_video_pointer','public_telegram_pointer','official_telegram'}
ACTIONS={'review_original','review_authority','review_date','check_scope','check_conflict','wait_refresh','find_primary','review_video','hold_archive','discard'}
PRIORITIES={'low','normal','high'}
ANNOUNCEMENT_SIGNALS={'update_mentioned','maintenance_mentioned','event_mentioned','offer_mentioned','start_mentioned','end_mentioned','reward_mentioned','discount_mentioned'}
ANGLE_LABELS={'read_announcement','explain_change','service_availability','participation','economy_impact','verify_conflict'}
def announcement_primary_angles(packet):
 a=packet.get('announcement')
 if a is None:return []
 signals=set(a['signals']);angles=set()
 if 'update_mentioned' in signals:angles.add('explain_change')
 if 'maintenance_mentioned' in signals:angles.add('service_availability')
 if 'event_mentioned' in signals:angles.add('participation')
 # A prize at an event or a transport patch isn't a separate economy story
 # by itself. A specifically mentioned discount can genuinely compete.
 if 'discount_mentioned' in signals or not angles and signals&{'offer_mentioned','reward_mentioned'}:angles.add('economy_impact')
 return sorted(angles or {'read_announcement'})
def announcement_options(packet):
 if 'announcement' not in packet:return []
 if packet['gate_reason']=='conflict':return ['verify_conflict']
 return announcement_primary_angles(packet)
def announcement_model_needed(packet):
 return 'announcement' in packet and (packet['gate_reason']=='conflict' or len(announcement_primary_angles(packet))>1)
def announcement_baseline(packet):
 options=announcement_options(packet)
 # Local heuristic: public service availability, participation, update,
 # then game economy. It is a suggestion, not a proven fact.
 for label in ('verify_conflict','service_availability','participation','explain_change','economy_impact','read_announcement'):
  if label in options:return label
 return None
def model_fields(packet):
 return {'priority','action','topic','refs'}|({'angle'} if 'announcement' in packet else set())

MODELS={'z-ai/glm-5.3-flash':{'prompt':.10,'completion':.35},'google/gemini-3.8-flash':{'prompt':1.05,'completion':5.2}}
DAY_CAP=.05
MAX_OUTPUT=500
MODEL_MAX_OUTPUT={'z-ai/glm-5.3-flash':1000,'google/gemini-3.8-flash':1000}
MAX_INPUT_BYTES=5000
MAX_INPUT_TOKENS=7000   # conservative UTF-8 bytes + protocol overhead

def required_action(kind,reason,verification):
 if reason=='conflict' or verification=='conflict':return 'check_conflict'
 if reason in ('dirty','stale_or_other','unavailable') or verification=='unavailable':return 'wait_refresh'
 if reason=='dismissed':return 'discard'
 if reason=='scope_unconfirmed':return 'check_scope'
 if reason in ('official_title_date_only','basis_missing_or_invalid'):return 'review_date' if kind=='official_update' else 'review_original'
 if reason=='outside_window':return 'hold_archive'
 if reason=='secondary_only':return 'find_primary'
 if verification in ('same_post_agreement','reply_available'):return 'review_authority'
 return 'review_original'
def build_packet(*,local_event_id,revision,kind,reason,verification,topics,sources,has_video_pointer=False,announcement=None):
 """Caller is the proof gate, not free-form external input.

 local_event_id is validated but never sent to the model. sources supplied are
 strict minimal descriptors; any extra field (e.g. actor or raw title) rejected.
 """
 if not isinstance(local_event_id,str) or not re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|arzhub:[0-9]{4}-[0-9]{2}-[0-9]{2}|official_tg:[1-9][0-9]{12,19}:[1-9][0-9]{0,9})',local_event_id):raise ValueError('event')
 if type(revision) is not int or not 1<=revision<=2**31-1 or kind not in KINDS or reason not in REASONS or verification not in VERIFICATION:raise ValueError('gate')
 if not isinstance(topics,list) or len(topics)>10 or any(not isinstance(x,str) or x not in TOPICS for x in topics):raise ValueError('topic')
 if not isinstance(sources,list) or not 1<=len(sources)<=12 or type(has_video_pointer) is not bool:raise ValueError('sources')
 clean=[]
 for i,s in enumerate(sources,1):
  if not isinstance(s,dict) or set(s)!={'type','date_precision','same_origin_group'}:raise ValueError('source shape')
  if s['type'] not in SOURCE_TYPES or s['date_precision'] not in ('exact','day','unknown') or type(s['same_origin_group']) is not int or not 1<=s['same_origin_group']<=12:raise ValueError('source values')
  clean.append(dict(ref=f'S{i}',**s))
 action=required_action(kind,reason,verification)
 packet=dict(kind=kind,gate_reason=reason,verification=verification,topics=sorted(set(topics)),sources=clean,
  required_action=action,has_video_pointer=has_video_pointer,independent_confirmation=False,publication_ready=False)
 if announcement is not None:
  if kind!='official_update' or not local_event_id.startswith('official_tg:') or not any(x['type']=='official_telegram' for x in clean):raise ValueError('announcement scope')
  if not isinstance(announcement,dict) or set(announcement)!={'signals','metrics'}:raise ValueError('announcement shape')
  signals,metrics=announcement['signals'],announcement['metrics']
  if not isinstance(signals,list) or not 1<=len(signals)<=len(ANNOUNCEMENT_SIGNALS) or any(not isinstance(x,str) or x not in ANNOUNCEMENT_SIGNALS for x in signals):raise ValueError('announcement signals')
  if not isinstance(metrics,list) or len(metrics)>3:raise ValueError('announcement metrics')
  normalized=[]
  for m in metrics:
   if not isinstance(m,dict) or set(m)!={'metric','value','qualifier'} or m['metric']!='discount_percent' or m['qualifier'] not in ('up_to_mentioned','exact_mentioned') or type(m['value']) is not int or not 1<=m['value']<=100 or 'discount_mentioned' not in signals:raise ValueError('announcement metric')
   normalized.append(dict(m))
  if len({(x['metric'],x['value'],x['qualifier']) for x in normalized})!=len(normalized):raise ValueError('duplicate metric')
  packet['announcement']=dict(signals=sorted(set(signals)),metrics=sorted(normalized,key=lambda x:(x['metric'],x['value'],x['qualifier'])))
 if len(json.dumps(packet,ensure_ascii=False).encode())>MAX_INPUT_BYTES:raise ValueError('packet cap')
 return dict(local_event_id=local_event_id,revision=revision,payload=packet)
def schema(packet):
 refs=[s['ref'] for s in packet['sources']]
 allowed_topics=packet['topics'] or ['none']
 spec={'type':'object','additionalProperties':False,'required':['priority','action','topic','refs'],
  'properties':{'priority':{'type':'string','enum':sorted(PRIORITIES)},'action':{'type':'string','enum':[packet['required_action']]},
   'topic':{'type':'string','enum':allowed_topics},'refs':{'type':'array','items':{'type':'string','enum':refs},'minItems':1,'maxItems':len(refs)}}}
 if 'announcement' in packet:
  spec['required'].append('angle');spec['properties']['angle']={'type':'string','enum':announcement_options(packet)}
 return spec
def validate(packet,result):
 """Reject unsupported references, values, fields or action. Never approve publication."""
 if not isinstance(result,dict) or set(result)!=model_fields(packet):raise ValueError('unexpected model fields')
 if result['priority'] not in PRIORITIES or result['action']!=packet['required_action'] or result['topic'] not in (packet['topics'] or ['none']):raise ValueError('unexpected model action')
 refs=result['refs'];allowed={s['ref'] for s in packet['sources']}
 if not isinstance(refs,list) or not 1<=len(refs)<=len(allowed) or any(not isinstance(r,str) or r not in allowed for r in refs) or len(set(refs))!=len(refs):raise ValueError('unknown evidence')
 # Unsupported/unavailable items are not high-priority news; conflict is a review
 # priority, never an editorial fact. Keep deterministic status exactly unchanged.
 priority='low' if packet['gate_reason'] in {'dismissed','unavailable','outside_window'} else result['priority']
 out=dict(priority=priority,action=result['action'],topic=result['topic'],refs=refs,
  verification=packet['verification'],publication_ready=False,independent_confirmation=False,human_review_required=True)
 if 'announcement' in packet:
  if result['angle'] not in announcement_options(packet):raise ValueError('unsupported editorial angle')
  out['angle']=result['angle']
 return out
def reserve_cost(model):
 if model not in MODELS:raise ValueError('unapproved model')
 p=MODELS[model]
 return (p['prompt']*MAX_INPUT_TOKENS+p['completion']*MODEL_MAX_OUTPUT[model])/1e6
def route(packet,day_reserved):
 if type(day_reserved) not in (int,float) or not 0<=day_reserved<=DAY_CAP:raise ValueError('budget')
 if packet['required_action'] in ('discard','hold_archive','wait_refresh') or ('announcement' in packet and not announcement_model_needed(packet)):return None
 model='z-ai/glm-5.3-flash'
 cost=reserve_cost(model)
 if day_reserved+cost>DAY_CAP:return None
 return dict(model=model,reservation=cost,provider={'data_collection':'deny','require_parameters':True,'max_price':{**MODELS[model],'request':0}},max_tokens=MODEL_MAX_OUTPUT[model])
def verifier(packet,cheap_suggestion,day_reserved):
 if cheap_suggestion.get('priority')!='high' and packet['gate_reason']!='conflict':return None
 model='google/gemini-3.8-flash';cost=reserve_cost(model)
 if type(day_reserved) not in (int,float) or not 0<=day_reserved<=DAY_CAP or day_reserved+cost>DAY_CAP:return None
 return dict(model=model,reservation=cost,provider={'data_collection':'deny','require_parameters':True,'max_price':{**MODELS[model],'request':0}},max_tokens=MODEL_MAX_OUTPUT[model])

