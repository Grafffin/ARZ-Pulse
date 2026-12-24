"""Replay K3's independent scenario specs via K1 and K2, not hand-written output.
Only add synthetic provenance specified by the scenario; never invent a direct
correction relation (r04 lacks one), authority, ownership or identity.
"""
import copy,json,sys
from pathlib import Path
from cases.brief import assemble_case
from cases.brief.demo import ev,H,T,U,NOW,SERVER,SUB
from cases.decisions import extract_decisions
from cases.context import extract_context,identity_digest,context_digest,authority_digest

ROOT=Path(__file__).resolve().parents[2]

def inputs(scenario):
    key=scenario['id'];anchor='fixture:'+key;subject_spec=scenario.get('subject',{});game=subject_spec.get('game_id')
    subject=dict(ref=SUB,game_id=game,alias=None,method='stable_game_id' if game else 'unresolved',evidence_refs=['evd:identity'])
    trigger=ev('trigger01',H('synthetic source anchor:'+key),'context_anchor',at=NOW-900)
    identity=ev('identity',identity_digest(SERVER,anchor,subject),'context_identity',authority='not_applicable')
    metadata=dict(mode='synthetic',as_of=NOW,server=dict(world='pc',key=SERVER,label='Синтетический сервер',evidence_refs=[trigger['id']]),character_ref=subject,participants=[dict(ref=SUB,role='affected_character',evidence_refs=[trigger['id']])],trigger=dict(kind='complaint',anchor=anchor,evidence_refs=[trigger['id']]),evidence=[trigger,identity])
    tokens={trigger['doc_key']:trigger['revision_token'],identity['doc_key']:identity['revision_token']}
    cs=dict(mode='synthetic',as_of=NOW,server_key=SERVER,case_anchor=anchor,subject=subject,evidence=[identity],observations=[])
    ds=dict(mode='synthetic',as_of=NOW,server_key=SERVER,subject=SUB,posts=[],authority_evidence=[],authority_attestations=[],current_tokens=tokens)
    for i,o in enumerate(scenario['observations']):
        ident='obs'+str(i).zfill(3);stamp=o.get('time',NOW-500+i*60)
        if o.get('role') in ('original_statement','reply_statement','appeal_statement'):
            body=o['text'];correction=o.get('correction_of_observation');prior=None
            if type(correction) is int and 0<=correction<len(ds['posts']):
                prior=ds['posts'][correction]['evidence']
                if '<canonical old source URL>' in body:body=body.replace('<canonical old source URL>',prior['source_url'])
                else:body+='\nИсправление к сообщению: '+prior['source_url']
            e=ev(ident,H(body),at=stamp,authority=o.get('authority','unverified'));e['locator']=dict(kind='text_span',digest=H(body),start=0,end=len(body),field='text_content');e['state']=o.get('source_state','current')
            if e['state']=='current':tokens[e['doc_key']]=e['revision_token']
            if o.get('authority_fixture')=='role_at_event':
                proof=ev(ident+'_authority',H('synthetic attestation:'+ident),'authority',at=stamp-1,authority='not_applicable',origin='fixture:authority1');ds['authority_evidence'].append(proof);tokens[proof['doc_key']]=proof['revision_token'];e['authority_refs']=[proof['id']]
                ds['authority_attestations'].append(dict(decision_doc_key=e['doc_key'],decision_revision=e['revision_token'],subject=SUB,server_key=SERVER,occurred_at=stamp,authority_refs=e['authority_refs']))
            row=dict(evidence=e,source_role=o['role'],subject=SUB,server_key=SERVER,text=body,visible=o.get('visible',body),occurred_at=T(stamp))
            if prior:row['correction_of']=[dict(doc_key=prior['doc_key'],revision_token=prior['revision_token'])]
            ds['posts'].append(row)
            continue
        pred=o.get('context')
        if pred=='alias_change':value=dict(from_alias=o['from_alias'],to_alias=o['to_alias'],game_id=o['game_id'])
        elif pred=='asset_relation':value=dict(asset_type='business',asset_game_id=o['asset_game_id'],asset_label='Синтетический объект',relation=o['relation'])
        elif pred=='list_entry':value=dict(list_label=o['list_label'],expanded_label=o['expanded_label'],organization='Фиктивная организация',scope=o['scope'],state='included',reason_game=None)
        elif o.get('role')=='discussion':pred='community_reaction';value=dict(kind='discussion',public_statement=None)
        else:continue
        r=dict(predicate=pred,value=value,subject=SUB,game_id=o.get('game_id'),server_key=o.get('server_key',SERVER),case_anchor=anchor,occurred_at=T(stamp if pred=='list_entry' else NOW),valid_from=T(o['valid_from']) if 'valid_from' in o else copy.deepcopy(U),valid_to=T(o['valid_to']) if 'valid_to' in o else copy.deepcopy(U),evidence_refs=['evd:'+ident])
        attested=o.get('documented') is True and o.get('case_linked') is True
        refs=['evd:'+ident+'_authority'] if attested else []
        e=ev(ident,context_digest(r),'context',authority='attested_at_event' if attested else 'unverified',refs=refs,origin=o.get('origin_group','fixture:publisher1'));cs['evidence'].append(e);tokens[e['doc_key']]=e['revision_token']
        if attested:
            proof=ev(ident+'_authority',authority_digest(r),'context_authority',authority='not_applicable',origin='fixture:authority1');cs['evidence'].append(proof);tokens[proof['doc_key']]=proof['revision_token']
        cs['observations'].append(r)
    return metadata,ds,cs,tokens

def run(s):
    m,d,c,t=inputs(s)
    def build():return assemble_case(metadata=m,parts=[extract_decisions(d),extract_context(c)],current_tokens=t)
    p=build();replay=build();d['posts'].reverse();c['evidence'].reverse();c['observations'].reverse();reordered=build()
    return {'packet':p,'replay_packet':replay,'reordered_packet':reordered}

if __name__=='__main__':
    spec=json.loads((ROOT/'tests/cases/adapter_replay.json').read_text())
    outputs={};failed={}
    for scenario in spec['scenarios']:
        try:outputs[scenario['id']]=run(scenario)
        except Exception as exc:failed[scenario['id']]=type(exc).__name__+': '+str(exc)
    Path(sys.argv[1]).write_text(json.dumps(outputs,ensure_ascii=False,indent=2))
    if failed:print('Assembly errors:',failed)
    print('Produced',len(outputs),'of',len(spec['scenarios']),'scenario outputs')
    raise SystemExit(bool(failed))
