"""Deterministic synthetic end-to-end inputs for the CaseV1 staging preview.
All names, values, timings and sources below are fictional.
"""
from __future__ import annotations
import copy, hashlib
from . import assemble_case
from cases.decisions import extract_decisions
from cases.context import authority_digest, context_digest, extract_context, identity_digest

NOW=1798092660
SERVER='pc:fixture'
ANCHOR='fixture:original'
SUB='sub:affected'
GAME='fictional-game-0001'
U=dict(utc=None,precision='unknown',basis='unknown')

def T(t):return dict(utc=t,precision='second',basis='explicit_utc')
def H(s):return hashlib.sha256(s.encode()).hexdigest()

def ev(key,body_sha,field='statement',at=NOW,authority='unverified',refs=(),origin='fixture:publisher1'):
    return dict(id='evd:'+key,provider='fixture',doc_key='fixture:'+key,
        revision_token=H('revision:'+key),source_url='https://example.invalid/fixture/'+key,
        origin_group=origin,source_scope='synthetic_fixture',observed_at=NOW,published_at=T(at),state='current',
        locator=dict(kind='structured_field',digest=body_sha,start=None,end=None,field=field),authority=authority,authority_refs=list(refs))

def demo_inputs(*,attested=True):
    # An original claim, two statements of opposite outcome, a filed appeal.
    # The second decision explicitly links to the first only with attestation.
    posts=[];proof=[];attestations=[]
    def post(key,text,role,at,c_authority=False):
        evidence=ev(key,H(text),at=at)
        # full input body bound to exact revision + visible representation
        evidence['locator']=dict(kind='text_span',digest=H(text),start=0,end=len(text),field='text_content')
        if c_authority and attested:
            auth=ev(key+'_authority',H('synthetic authority record:'+key),field='authority',at=at-1,authority='not_applicable',origin='fixture:authority1')
            proof.append(auth);evidence['authority']='attested_at_event';evidence['authority_refs']=[auth['id']]
            attestations.append(dict(decision_doc_key=evidence['doc_key'],decision_revision=evidence['revision_token'],subject=SUB,server_key=SERVER,occurred_at=at,authority_refs=evidence['authority_refs']))
        row=dict(evidence=evidence,source_role=role,subject=SUB,server_key=SERVER,text=text,visible=text,occurred_at=T(at))
        posts.append(row);return row
    original=post('original','Меня забанили на 30 дней.','original_statement',NOW-600)
    first=post('reply001','Бан оставлен в силе.','reply_statement',NOW-480,True)
    post('appeal01','Апелляция подана.','appeal_statement',NOW-300)
    last=post('revisit1','Бан отменен.'+('\nИсправление к сообщению: '+first['evidence']['source_url'] if attested else ''),'reply_statement',NOW-120,True)
    if attested:last['correction_of']=[dict(doc_key=first['evidence']['doc_key'],revision_token=first['evidence']['revision_token'])]
    subject=dict(ref=SUB,game_id=GAME,alias=None,method='stable_game_id',evidence_refs=['evd:identity'])
    identity=ev('identity',identity_digest(SERVER,ANCHOR,subject),field='context_identity',authority='not_applicable')
    context=dict(mode='synthetic',as_of=NOW,server_key=SERVER,case_anchor=ANCHOR,subject=subject,evidence=[identity],observations=[])
    def context_record(key,predicate,value,verified=False):
        r=dict(predicate=predicate,value=value,subject=SUB,game_id=GAME,server_key=SERVER,case_anchor=ANCHOR,
           occurred_at=T(NOW),valid_from=T(NOW-60),valid_to=T(NOW+3600),evidence_refs=['evd:'+key])
        ar=['evd:'+key+'_authority'] if verified else []
        context['evidence'].append(ev(key,context_digest(r),field='context',authority='attested_at_event' if ar else 'unverified',refs=ar))
        if verified:context['evidence'].append(ev(key+'_authority',authority_digest(r),field='context_authority',authority='not_applicable',origin='fixture:independent1'))
        context['observations'].append(r)
    context_record('role001','role',dict(role_game='Лидер игровой организации',organization='Фиктивная организация',state='held'),True)
    context_record('owned001','asset_relation',dict(asset_type='business',asset_game_id='fictional-asset1',asset_label='Игровой магазин',relation='owned'),True)
    context_record('valuation001','asset_valuation',dict(asset_type='business',asset_game_id='fictional-asset1',currency='SA$',low='10000',high='20000',basis='comparable_completed_sale',sample_count=3),True)
    evidence=[original['evidence'],first['evidence'],identity,*proof]
    metadata=dict(mode='synthetic',as_of=NOW,server=dict(world='pc',key=SERVER,label='Синтетический сервер',evidence_refs=['evd:original']),character_ref=subject,
        participants=[dict(ref=SUB,role='affected_character',evidence_refs=['evd:original']),dict(ref='sub:claimant01',role='claimant',evidence_refs=['evd:original']),dict(ref='sub:decision01',role='decision_author',evidence_refs=['evd:reply001'])],
        trigger=dict(kind='complaint',anchor=ANCHOR,evidence_refs=['evd:original']),evidence=evidence)
    decision_input=dict(mode='synthetic',as_of=NOW,server_key=SERVER,subject=SUB,posts=posts,authority_evidence=proof,authority_attestations=attestations)
    tokens={e['doc_key']:e['revision_token'] for e in [*[r['evidence'] for r in posts],*proof,*context['evidence']]}
    decision_input['current_tokens']=tokens
    return metadata,decision_input,context,tokens

def build_demo(*,attested=True):
    metadata,decision,context,tokens=demo_inputs(attested=attested)
    result=assemble_case(metadata=metadata,parts=[extract_decisions(decision),extract_context(context)],current_tokens=tokens)
    return result,tokens
