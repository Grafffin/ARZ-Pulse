"""No live source; synthetic scoped game object records and locator proofs."""
import copy
import hashlib
import json
import os
import unittest
from pathlib import Path

from cases.context import authority_digest, context_digest, extract_context, identity_digest

NOW = 1798092660
SERVER = 'pc:fixture'
ANCHOR = 'fixture:original'
SUB = 'sub:affected'
GAME = 'fictional-game-0001'
U = dict(utc=None, precision='unknown', basis='unknown')


def T(t):
    return dict(utc=t, precision='second', basis='explicit_utc')


def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()


def ev(id, digest, field='context', *, origin='fixture:publisher1', authority='unverified', refs=(), state='current', observed=NOW):
    return dict(id='evd:'+id, provider='fixture', doc_key='fixture:'+id, revision_token=sha('revision:'+id), source_url='https://example.invalid/fixture/'+id,
                origin_group=origin, source_scope='synthetic_fixture', observed_at=observed, published_at=T(observed), state=state,
                locator=dict(kind='structured_field', digest=digest, start=None, end=None, field=field), authority=authority, authority_refs=list(refs))


def fixture(*, resolved=True):
    subject = dict(ref=SUB, game_id=GAME if resolved else None, alias=None, method='stable_game_id' if resolved else 'unresolved', evidence_refs=['evd:identity'])
    e = ev('identity', identity_digest(SERVER, ANCHOR, subject), 'context_identity', authority='not_applicable')
    return dict(mode='synthetic', as_of=NOW, server_key=SERVER, case_anchor=ANCHOR, subject=subject, evidence=[e], observations=[])


def add(s, id, predicate, value, *, game_id=GAME, server_key=SERVER, anchor=ANCHOR, occurred=NOW, since=None, until=None, attested=False, state='current', observed=NOW):
    r = dict(predicate=predicate, value=value, subject=SUB, game_id=game_id, server_key=server_key, case_anchor=anchor,
             occurred_at=T(occurred), valid_from=T(since) if since is not None else copy.deepcopy(U), valid_to=T(until) if until is not None else copy.deepcopy(U), evidence_refs=['evd:'+id])
    ars = ['evd:'+id+'_authority'] if attested else []
    s['evidence'].append(ev(id, context_digest(r), authority='attested_at_event' if attested else 'unverified', refs=ars, state=state, observed=observed))
    if ars:
        s['evidence'].append(ev(id+'_authority', authority_digest(r), field='context_authority', origin='fixture:attested1', authority='not_applicable'))
    s['observations'].append(r)
    return r


def role(state='held'):
    return dict(role_game='Лидер игровой организации', organization='Фиктивная организация', state=state)


def asset(relation='owned', asset_id='fictional-asset1'):
    return dict(asset_type='business', asset_game_id=asset_id, asset_label='Игровой магазин', relation=relation)


def valuation(currency='SA$', **kw):
    v = dict(asset_type='business', asset_game_id='fictional-asset1', currency=currency, low='10000', high='20000', basis='comparable_completed_sale', sample_count=3)
    v.update(kw)
    return v


def listing(state='included', scope='Организация на фиктивном сервере'):
    return dict(list_label='ЧСП', expanded_label=None, organization='Фиктивная организация', scope=scope, state=state, reason_game=None)


def by_p(result, p):
    return [c for c in result['claims'] if c['predicate'] == p]


def missing(result, field, reason):
    return any(m['field'] == field and m['reason'] == reason for m in result['missing'])


class ContextTests(unittest.TestCase):
    def test_real_input_rejected(self):
        s = fixture(); s['mode'] = 'live'
        with self.assertRaises(ValueError): extract_context(s)

    def test_empty_no_negative_assertion(self):
        result = extract_context(fixture())
        self.assertEqual(result['claims'], [])
        self.assertTrue(missing(result, 'assets', 'not_observed'))

    def test_valid_role_reported(self):
        s=fixture(); add(s,'role1','role',role())
        r=extract_context(s); self.assertEqual(by_p(r,'role')[0]['state'],'reported'); self.assertEqual(r['roles'],[by_p(r,'role')[0]['id']]); self.assertIn('evd:identity', by_p(r,'role')[0]['evidence_refs'])

    def test_attested_role_verified(self):
        s=fixture(); add(s,'role1','role',role(),attested=True)
        r=extract_context(s); self.assertEqual(by_p(r,'role')[0]['state'],'verified'); self.assertTrue({'evd:role1','evd:role1_authority','evd:identity'}.issubset(by_p(r,'role')[0]['evidence_refs']))

    def test_wrong_authority_digest_no_claim(self):
        s=fixture(); add(s,'role1','role',role(),attested=True);s['evidence'][-1]['locator']['digest']=sha('other')
        r=extract_context(s);self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','permission_not_verified'))

    def test_authority_same_origin_no_claim(self):
        s=fixture();add(s,'role1','role',role(),attested=True);s['evidence'][-1]['origin_group']=s['evidence'][-2]['origin_group']
        self.assertFalse(by_p(extract_context(s),'role'))

    def test_wrong_server(self):
        s=fixture();add(s,'role1','role',role(),server_key='pc:other')
        r=extract_context(s);self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','different_server'))

    def test_same_alias_different_id(self):
        s=fixture();s['subject']['alias']='Fictional_Name';add(s,'role1','role',role(),game_id='other-id')
        self.assertFalse(by_p(extract_context(s),'role'))

    def test_unresolved_subject_no_person_context(self):
        s=fixture(resolved=False);add(s,'role1','role',role());r=extract_context(s)
        self.assertFalse(by_p(r,'role')); self.assertTrue(missing(r,'character_ref.game_id','identity_unresolved'))

    def test_wrong_case_anchor(self):
        s=fixture();add(s,'asset1','asset_relation',asset(),anchor='fixture:othercase');r=extract_context(s)
        self.assertFalse(by_p(r,'asset_relation'));self.assertTrue(missing(r,'assets','identity_unresolved'))

    def test_game_id_must_be_bound(self):
        s=fixture();s['evidence'][0]['locator']['digest']=sha('unsupported');add(s,'role1','role',role());r=extract_context(s)
        self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'character_ref.game_id','identity_unresolved'))

    def test_scope_digest_tamper(self):
        s=fixture();r=add(s,'role1','role',role());r['value']['organization']='Другая игра';result=extract_context(s)
        self.assertFalse(by_p(result,'role'));self.assertTrue(missing(result,'roles','not_observed'))

    def test_stale_current_role(self):
        s=fixture();add(s,'role1','role',role(),occurred=NOW-100,since=NOW-200,until=NOW-1)
        r=extract_context(s);self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','stale'))

    def test_unknown_current_role_interval(self):
        s=fixture();add(s,'role1','role',role(),occurred=NOW-100)
        r=extract_context(s);self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','not_observed'))

    def test_current_interval_contains_as_of(self):
        s=fixture();add(s,'role1','role',role(),occurred=NOW-100,since=NOW-200,until=NOW+1)
        self.assertEqual(len(by_p(extract_context(s),'role')),1)

    def test_future_observation_omitted(self):
        s=fixture();add(s,'role1','role',role(),observed=NOW+1)
        self.assertFalse(by_p(extract_context(s),'role'))

    def test_achievement_not_assumed_awarded(self):
        s=fixture();add(s,'achieve1','achievement',dict(label='Игровая медаль',state='reported'),attested=True)
        self.assertEqual(by_p(extract_context(s),'achievement')[0]['state'],'reported')

    def test_exact_alias_change(self):
        s=fixture();add(s,'rename1','alias_change',dict(from_alias='Fictional_A',to_alias='Fictional_B',game_id=GAME),occurred=NOW-100)
        self.assertEqual(len(by_p(extract_context(s),'alias_change')),1)

    def test_wrong_alias_change_game_id(self):
        s=fixture();add(s,'rename1','alias_change',dict(from_alias='Fictional_A',to_alias='Fictional_B',game_id='other-id'))
        self.assertFalse(by_p(extract_context(s),'alias_change'))

    def test_inconsistent_alias_changes_conflict(self):
        s=fixture();add(s,'rename1','alias_change',dict(from_alias='Fictional_A',to_alias='Fictional_B',game_id=GAME));add(s,'rename2','alias_change',dict(from_alias='Fictional_A',to_alias='Fictional_C',game_id=GAME));r=extract_context(s)
        self.assertEqual({c['state'] for c in by_p(r,'alias_change')},{'disputed'});self.assertEqual(r['conflicts'][0]['kind'],'identity')

    def test_only_confirmed_ownership_allows_valuation(self):
        s=fixture();add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',valuation());r=extract_context(s)
        self.assertEqual(len(by_p(r,'asset_valuation')),1);self.assertEqual(by_p(r,'asset_valuation')[0]['value']['currency'],'SA$')

    def test_reported_ownership_no_value(self):
        s=fixture();add(s,'asset1','asset_relation',asset());add(s,'value1','asset_valuation',valuation());r=extract_context(s)
        self.assertFalse(by_p(r,'asset_valuation'));self.assertTrue(missing(r,'assets.valuation','not_observed'))

    def test_rental_bid_and_winner_are_not_ownership(self):
        for rel in ['rented','bid','won_auction','listed']:
            with self.subTest(rel=rel):
                s=fixture();add(s,'asset1','asset_relation',asset(rel),attested=True);add(s,'value1','asset_valuation',valuation());r=extract_context(s)
                self.assertFalse(by_p(r,'asset_valuation'));self.assertEqual(by_p(r,'asset_relation')[0]['value']['relation'],rel)

    def test_transfer_conflicts_with_old_ownership(self):
        s=fixture();add(s,'asset1','asset_relation',asset(),occurred=NOW-100,since=NOW-200,until=NOW+100,attested=True);add(s,'transfer1','asset_relation',asset('transferred'),occurred=NOW-50,attested=True);add(s,'value1','asset_valuation',valuation());r=extract_context(s)
        self.assertFalse(by_p(r,'asset_valuation'));self.assertTrue(missing(r,'assets','conflicting'));self.assertEqual({c['state'] for c in by_p(r,'asset_relation')},{'disputed'})

    def test_new_ownership_after_transfer(self):
        s=fixture();add(s,'transfer1','asset_relation',asset('transferred'),occurred=NOW-100,attested=True);add(s,'asset1','asset_relation',asset(),occurred=NOW-10,since=NOW-10,until=NOW+100,attested=True);add(s,'value1','asset_valuation',valuation());r=extract_context(s)
        self.assertEqual(len(by_p(r,'asset_valuation')),1);self.assertFalse(r['conflicts'])

    def test_invalid_currency_and_range(self):
        for v in [valuation('$'),valuation(low='50000',high='10000'),valuation(sample_count=None),valuation(basis='official_fixed_price')]:
            with self.subTest(v=v):
                s=fixture();add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',v);self.assertFalse(by_p(extract_context(s),'asset_valuation'))

    def test_currency_separate_without_sum(self):
        s=fixture();add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',valuation());add(s,'value2','asset_valuation',valuation('VC$'));r=extract_context(s)
        self.assertEqual({x['value']['currency'] for x in by_p(r,'asset_valuation')},{'SA$','VC$'});self.assertNotIn('wealth',r)

    def test_expired_list_not_current(self):
        s=fixture();add(s,'list1','list_entry',listing(),occurred=NOW-100,since=NOW-200,until=NOW-1);r=extract_context(s)
        self.assertFalse(by_p(r,'list_entry'));self.assertTrue(missing(r,'list_entries','stale'))

    def test_explicit_expired_list_allowed_as_event(self):
        s=fixture();add(s,'list1','list_entry',listing('expired'),occurred=NOW-10,attested=True);r=extract_context(s)
        self.assertEqual(by_p(r,'list_entry')[0]['value']['state'],'expired');self.assertIsNone(by_p(r,'list_entry')[0]['value']['expanded_label'])

    def test_list_scope_unknown(self):
        s=fixture();add(s,'list1','list_entry',listing(scope='unknown'));r=extract_context(s)
        self.assertFalse(by_p(r,'list_entry'));self.assertTrue(missing(r,'list_entries','ambiguous'))

    def test_list_removal_conflict(self):
        s=fixture();add(s,'list1','list_entry',listing(),occurred=NOW-100,since=NOW-200,until=NOW+1);add(s,'list2','list_entry',listing('excluded'),occurred=NOW-50);r=extract_context(s)
        self.assertEqual(r['conflicts'][0]['kind'],'list_state');self.assertEqual({c['state'] for c in by_p(r,'list_entry')},{'disputed'})

    def test_reaction_unresolved_case_can_be_reported_not_fact(self):
        s=fixture(resolved=False);add(s,'react1','community_reaction',dict(kind='criticism',public_statement='Критика игрового решения'),game_id=None,attested=True);r=extract_context(s)
        c=by_p(r,'community_reaction')[0];self.assertEqual(c['state'],'reported');self.assertEqual(c['modality'],'opinion')

    def test_exact_video_pointer_only(self):
        s=fixture(resolved=False);add(s,'video1','video_pointer',dict(kind='exact_forum_link',content_verified=False),game_id=None);add(s,'video2','video_pointer',dict(kind='candidate',content_verified=False),game_id=None);add(s,'video3','video_pointer',dict(kind='exact_official_link',content_verified=True),game_id=None);r=extract_context(s)
        self.assertEqual(len(by_p(r,'video_pointer')),1);self.assertFalse(by_p(r,'video_pointer')[0]['value']['content_verified'])

    def test_withdrawn_and_historical_not_asserted(self):
        for state in ['withdrawn','historical','unavailable']:
            with self.subTest(state=state):
                s=fixture();add(s,'role1','role',role(),state=state);r=extract_context(s)
                self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','stale'))

    def test_competing_revisions_are_rejected(self):
        s=fixture();add(s,'role1','role',role());e=copy.deepcopy(s['evidence'][-1]);e['id']='evd:role2';e['revision_token']=sha('other revision');s['evidence'].append(e);r=extract_context(s)
        self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','conflicting'))

    def test_same_or_later_tombstone_prevents_cached_claim(self):
        s=fixture();add(s,'role1','role',role());e=copy.deepcopy(s['evidence'][-1]);e['id']='evd:tombstone';e['state']='withdrawn';s['evidence'].append(e);r=extract_context(s)
        self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','conflicting'))

    def test_insufficient_comparable_sample_reason(self):
        s=fixture();add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',valuation(sample_count=None));r=extract_context(s)
        self.assertFalse(by_p(r,'asset_valuation'));self.assertTrue(missing(r,'assets.valuation','insufficient_sample'))

    def test_duplicate_evidence_id_mismatch_rejected(self):
        s=fixture();add(s,'role1','role',role());e=copy.deepcopy(s['evidence'][-1]);e['source_url']='https://example.invalid/other';s['evidence'].append(e);r=extract_context(s)
        self.assertFalse(by_p(r,'role'));self.assertTrue(missing(r,'roles','conflicting'))

    def test_no_live_url_or_real_scope(self):
        s=fixture();add(s,'role1','role',role());s['evidence'][-1]['source_url']='https://example.com/a';self.assertFalse(by_p(extract_context(s),'role'))

    def test_unknown_fields_and_contact_value_rejected(self):
        s=fixture();add(s,'role1','role',dict(role_game='Должность',organization='@contact',state='held'));add(s,'role2','role',dict(role(), personal_id='x'))
        self.assertFalse(by_p(extract_context(s),'role'))

    def test_replay_order_and_dedup(self):
        s=fixture();r=add(s,'role1','role',role(),attested=True);add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',valuation());s['observations'].append(copy.deepcopy(r)); a=extract_context(s)
        s['observations'].reverse();s['evidence'].reverse();b=extract_context(s)
        self.assertEqual(a,b);self.assertEqual(len(by_p(a,'role')),1)

    def test_generated_fragments_casev1_schema(self):
        try: import jsonschema
        except ImportError: self.skipTest('jsonschema optional, schema integration only')
        base=Path(os.environ.get('CASEV1_CONTRACT_DIR', str(Path(__file__).resolve().parents[2] / 'contracts')))
        schema=json.loads((base/'case_v1.schema.json').read_text()); case=json.loads((base/'case_v1.synthetic.json').read_text())
        s=fixture();add(s,'asset1','asset_relation',asset(),attested=True);add(s,'value1','asset_valuation',valuation());add(s,'list1','list_entry',listing());add(s,'role1','role',role());add(s,'react1','community_reaction',dict(kind='criticism',public_statement='Игровая дискуссия'));add(s,'video1','video_pointer',dict(kind='exact_forum_link',content_verified=False));r=extract_context(s)
        case['character_ref'] = copy.deepcopy(s['subject'])
        for key, rows in r.items(): case[key].extend(rows)
        jsonschema.Draft202012Validator(schema).validate(case)
        claims={c['id'] for c in case['claims']}; evidence={e['id'] for e in case['evidence']}
        for c in r['claims']: self.assertTrue(set(c['evidence_refs']) <= evidence)
        for x in r['timeline']: self.assertTrue(set(x['claim_refs']) <= claims)
        for x in r['conflicts']: self.assertTrue(set(x['claim_refs']) <= claims and set(x['evidence_refs']) <= evidence)
        for x in r['missing']: self.assertTrue(set(x['evidence_refs']) <= evidence)


if __name__ == '__main__': unittest.main()
