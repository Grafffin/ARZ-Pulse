"""C0 structural tests. A1/B1/Q1 must implement semantic replay separately."""
import copy, hashlib, json
from pathlib import Path
import jsonschema
p=Path(__file__).resolve().parent
v={}
for k in ('signal_v1','event_v1','signal_engagement_v1'):
 s=json.loads((p/(k+'.schema.json')).read_text());jsonschema.Draft202012Validator.check_schema(s);v[k]=jsonschema.Draft202012Validator(s)
now=1798092660
sig=dict(schema_version='signal.v1',source_id='fixture:source',message_id='fixture:1',revision=1,status='active',published_at=None,observed_at=now,server={'world':'pc','key':'pc:fixture'},origin_group=None,text_hash=hashlib.sha256(b'fixture').hexdigest(),evidence_refs=[],hype_score=None,modality='reported')
member={k:sig[k] for k in ('source_id','message_id','revision')};anchor={k:sig[k] for k in ('source_id','message_id')}
event_id='event:'+hashlib.sha256(json.dumps(['event.v1',anchor['source_id'],anchor['message_id']],separators=(',',':')).encode()).hexdigest()[:32]
event=dict(schema_version='event.v1',event_id=event_id,anchor=anchor,revision=1,member_keys=[member],evidence_refs=[],first_seen=now,last_changed=now,new_claim_refs=[],conflicts=[],hype_score=None,confidence_score=None,news_value=None,decision='watch',server=sig['server'],state='current',publication_ready=False)
eng=dict(schema_version='signal.engagement.v1',member=member,observed_at=now,views=None,reactions=0,comments=None)
for k,x in [('signal_v1',sig),('event_v1',event),('signal_engagement_v1',eng)]:v[k].validate(x)
d=copy.deepcopy(sig);d.update(status='deleted',revision=2,text_hash=None,hype_score=None,evidence_refs=[]);v['signal_v1'].validate(d)
for k,x,change in [('signal_v1',sig,{'origin_group':''}),('signal_v1',d,{'text_hash':sig['text_hash']}),('signal_v1',sig,{'personal_name':'not allowed'}),('event_v1',event,{'publication_ready':True}),('event_v1',event,{'confidence_score':101}),('signal_engagement_v1',eng,{'views':-1})]:
 y=copy.deepcopy(x);y.update(change);assert not v[k].is_valid(y),(k,change)
print('C0 schema: 4 positive, 6 negative structural examples passed. No semantic replay/production claim.')
