"""Create independently specified synthetic regression fixtures; deterministic."""
import copy,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
NOW=1798092660
T=lambda x:dict(utc=x,precision='second' if x is not None else 'unknown',basis='explicit_utc' if x is not None else 'unknown')
H=lambda s:hashlib.sha256(s.encode()).hexdigest()
def E(id,at=NOW-600,authority='unverified',refs=(),state='current',origin=None):
    return dict(id='evd:'+id,provider='fixture',doc_key='fixture:'+id,revision_token=H(id+'r1'),source_url='https://example.invalid/q/'+id,origin_group=origin or 'fixture:'+id,source_scope='synthetic_fixture',observed_at=at+5,published_at=T(at),state=state,locator=dict(kind='structured_field',digest=H(id),start=None,end=None,field='game.statement'),authority=authority,authority_refs=list(refs))
def C(id,p,v,ev='evd:anchor',at=NOW-550,state='reported',mod='statement',start=None,end=None,sup=(),server='pc:fixture',subject='sub:affected'):
    return dict(id='clm:'+id,predicate=p,subject=subject,value=v,modality=mod,state=state,server_key=server,occurred_at=T(at),valid_from=T(start),valid_to=T(end),evidence_refs=[ev],refuting_refs=[],supersedes=list(sup))
BAN=dict(kind='ban',duration_value=30,duration_unit='days',reason_game=None)
DEC=lambda o:dict(outcome=o,scope='sanction')
PROP=lambda relation='owned':dict(asset_type='business',asset_game_id='fixture-asset-17',asset_label='Учебный объект',relation=relation)
VAL=dict(asset_type='business',asset_game_id='fixture-asset-17',currency='SA$',low='100',high='180',basis='comparable_completed_sale',sample_count=3)
LIST=dict(list_label='ЧСП',expanded_label=None,organization='Учебная организация',scope='pc:fixture:org',state='included',reason_game=None)

def base(id):
    return dict(schema_version='case.v1',case_id='case:'+id,revision=1,input_digest=H(id),mode='synthetic',as_of=NOW,server=dict(world='pc',key='pc:fixture',label='Учебный сервер',evidence_refs=['evd:anchor']),character_ref=dict(ref='sub:affected',game_id=None,alias=None,method='unresolved',evidence_refs=['evd:anchor']),participants=[dict(ref='sub:affected',role='affected_character',evidence_refs=['evd:anchor'])],trigger=dict(kind='complaint',anchor='fixture:anchor',evidence_refs=['evd:anchor']),timeline=[],sanction=[],appeal=[],rule_version=[],roles=[],assets=[],list_entries=[],claims=[],evidence=[E('anchor')],conflicts=[],missing=[dict(field='character_ref.game_id',reason='identity_unresolved',evidence_refs=[])],news_reasons=[],scores=dict(news_value=None,hype=None,confidence=None),next_checks=[],decision=dict(state='research',reason_codes=['unverified_authority']),publication_ready=False)
def stable(p):p['character_ref'].update(method='stable_game_id',game_id='g-fixture-42',alias='Test_Actor');p['missing']=[];return p
def add(p,*claims):
    for c in claims:
        p['claims'].append(copy.deepcopy(c)); pred=c['predicate']; i=c['id']; sec={'sanction':'sanction','decision':'sanction','appeal':'appeal','rule':'rule_version','role':'roles','achievement':'roles','asset_relation':'assets','asset_valuation':'assets','list_entry':'list_entries'}.get(pred)
        if sec:p[sec].append(i)
    return p
def auth(p):p['evidence'] += [E('official',authority='attested_at_event',refs=['evd:roleproof']), E('roleproof',authority='not_applicable')];return p
cases=[]
def put(id,title,category,p,errors=(),rationale=''):
    cases.append(dict(id=id,title=title,category=category,packet=p,expect_valid=not errors,expected_error_codes=list(errors),rationale=rationale))
def create(id,title,cat,configure,errors=(),reason=''):
    p=base(id);configure(p);put(id,title,cat,p,errors,reason)
# Positive, meaningful and uncertain examples. These are not API outputs.
create('pos-claim','Заявление 30 дней без доказанного решения','decision',lambda p:add(p,C('alleg','sanction',BAN,mod='allegation')),reason='reported is useful; no forced guilt.')
create('pos-procedural','Закрытие по процедуре','decision',lambda p:add(p,C('proc','decision',dict(outcome='procedural',scope='complaint'))),reason='Procedural statement, not sanction.')
def imposed(p):auth(p);add(p,C('ban01','sanction',BAN,ev='evd:official',mod='decision',state='verified'));p['decision']=dict(state='draft',reason_codes=['attested_game_statement'])
create('pos-ban','Подтверждённое игровое постановление','decision',imposed,reason='Explicit synthetic authority at event permits verified sanction.')
def revoked(p):
    auth(p);add(p,C('old01','decision',DEC('imposed'),ev='evd:official',mod='decision',state='superseded',at=NOW-500),C('new01','decision',DEC('revoked'),ev='evd:official',mod='correction',state='verified',at=NOW-50,sup=['clm:old01']))
    p['timeline']=[dict(phase='decision',occurred_at=T(NOW-500),claim_refs=['clm:old01']),dict(phase='correction',occurred_at=T(NOW-50),claim_refs=['clm:new01'])]
create('pos-revoke','Отмена с сохранением старой версии','decision',revoked,reason='No active old decision and proper chronology.')
create('pos-appeal','Апелляция ожидает рассмотрения','appeal',lambda p:add(p,C('app01','appeal',dict(state='filed',case_link=None))),reason='Appeal filing is not rescission.')
create('pos-rule','Правило не удалось датировать','rule',lambda p:add(p,C('rule1','rule',dict(rule_id='R-1',version=None,effective_from=T(None),effective_to=T(None),comparison='not_checked'))),reason='Unknown rule version is explicitly retained.')
create('pos-role','Подтверждённая игровая роль','context',lambda p:add(stable(p),C('role1','role',dict(role_game='Учебный лидер',organization='Вымышленная группа',state='held'),state='verified')),reason='Stable game ID scope and direct evidence.')
create('pos-rename','Смена имени того же игрового ID','identity',lambda p:add(stable(p),C('alias1','alias_change',dict(from_alias='Former_Actor',to_alias='Test_Actor',game_id='g-fixture-42'),state='verified',at=NOW-100)),reason='Explicit same scoped stable ID.')
def property_ok(p):stable(p);add(p,C('own01','asset_relation',PROP(),state='verified',start=NOW-500),C('val01','asset_valuation',VAL,state='verified',at=NOW-100))
create('pos-owned-price','Ориентир цены принадлежащего объекта','assets',property_ok,reason='Known ownership and comparable range in one currency.')
create('pos-list-old','Историческая запись с истёкшим периодом','list',lambda p:add(stable(p),C('list01','list_entry',LIST,state='verified',at=NOW-400,start=NOW-500,end=NOW-200)),reason='Historical inclusion remains dated; not current status.')
create('pos-list-unknown','ЧСП без выдуманной расшифровки','list',lambda p:add(stable(p),C('list02','list_entry',dict(LIST,state='reported_included'))),reason='Literal name and local scope; no inferred guilt.')
create('pos-pointer','Точная ссылка без просмотра видео','video',lambda p:add(p,C('video1','video_pointer',dict(kind='exact_forum_link',content_verified=False),mod='reference')),reason='Metadata pointer is not verification.')
def conflict_ok(p):
    p['evidence'].append(E('other'));add(p,C('conf1','decision',DEC('imposed')),C('conf2','decision',DEC('revoked'),ev='evd:other'));p['conflicts']=[dict(kind='decision',claim_refs=['clm:conf1','clm:conf2'],evidence_refs=['evd:anchor','evd:other'],state='unresolved')]
create('pos-conflict','Несовместимые заявления на исследование','conflict',conflict_ok,reason='Preserve both; research allowed.')
# Negative independent attacks on contract. Exact expected error code required.
create('neg-ban-author','Никто не подтвердил полномочия','decision',lambda p:add(p,C('ban01','sanction',BAN,state='verified',mod='decision')),['verified_sanction_without_authority'],'Closed or text alone not evidence of authority.')
create('neg-ban-alleg','Обвинение выдано за факт','decision',lambda p:(auth(p),add(p,C('ban01','sanction',BAN,ev='evd:official',state='verified',mod='allegation'))),['verified_allegation'])
create('neg-future-admin','Роль дана будущим наблюдением','decision',lambda p:(imposed(p),p['evidence'][-1].update(observed_at=NOW+500)),['future_observation'])
create('neg-authority-self','Автор сам себе подтверждает полномочие','decision',lambda p:(auth(p),p['evidence'][1].update(authority_refs=['evd:official']),add(p,C('ban01','sanction',BAN,ev='evd:official',state='verified',mod='decision'))),['authority_cycle'])
create('neg-appeal-draft','Апелляция превращена в готовую историю о решении','appeal',lambda p:(add(p,C('app01','appeal',dict(state='filed',case_link=None))),p['decision'].update(state='draft')),['draft_without_verified_decision'])
create('neg-revoke-old','Отмена не снимает старую активную версию','decision',lambda p:(revoked(p),p['claims'][0].update(state='verified')),['supersession_not_retracted'])
create('neg-revoke-order','Отмена раньше решения','decision',lambda p:(revoked(p),p['claims'][1].update(occurred_at=T(NOW-550))),['supersession_out_of_order'])
create('neg-cross-server','Одинаковый ник на другом сервере','identity',lambda p:add(stable(p),C('role1','role',dict(role_game='Учебный лидер',organization=None,state='held'),state='verified',server='pc:other')),['server_mismatch','context_without_identity'])
create('neg-nick-only','Неоднозначный ник выдаёт имущество','identity',lambda p:add(p,C('own01','asset_relation',PROP(),state='verified')),['context_without_identity'])
create('neg-rename-id','Смена имени с чужим ID','identity',lambda p:add(stable(p),C('alias1','alias_change',dict(from_alias='Former_Actor',to_alias='Test_Actor',game_id='g-other'),state='verified')),['alias_id_mismatch'])
create('neg-rent-price','Аренда выдана за подтверждённое владение','assets',lambda p:(property_ok(p),p['claims'][0]['value'].update(relation='rented')),['valuation_without_ownership'])
create('neg-bid-price','Ставка не передаёт имущество','assets',lambda p:(property_ok(p),p['claims'][0]['value'].update(relation='bid')),['valuation_without_ownership'])
create('neg-transferred','Проданный объект всё ещё оценён как принадлежащий','assets',lambda p:(property_ok(p),p['claims'][0].update(valid_to=T(NOW-300))),['valuation_without_ownership'])
create('neg-range','Неверный диапазон игровой цены','assets',lambda p:(property_ok(p),p['claims'][1]['value'].update(low='500',high='100')),['inverted_price_range'])
create('neg-currency','Голый знак доллара не является игровой валютой','currency',lambda p:(property_ok(p),p['claims'][1]['value'].update(currency='$')),['schema_invalid'])
create('neg-list-expiry','Просроченный список выдан за текущий','list',lambda p:add(stable(p),C('list01','list_entry',LIST,state='verified',at=NOW-50,start=NOW-500,end=NOW-200)),['expired_list_current'])
create('neg-rule-effective','Будущие правила применены ретроактивно','rule',lambda p:add(p,C('rule1','rule',dict(rule_id='R-1',version='2',effective_from=T(NOW-20),effective_to=T(None),comparison='consistent'),at=NOW-400)),['rule_not_effective'])
create('neg-rule-no-version','Неизвестная редакция объявлена применимой','rule',lambda p:add(p,C('rule1','rule',dict(rule_id='R-1',version=None,effective_from=T(None),effective_to=T(None),comparison='apparent_discrepancy'))),['rule_version_unknown'])
create('neg-dup-claim','Два объекта с одним ID claim','replay',lambda p:(add(p,C('same1','sanction',BAN)),p['claims'].append(copy.deepcopy(p['claims'][0]))),['duplicate_claim_id'])
create('neg-dup-evidence','Два объекта с одним ID evidence','replay',lambda p:p['evidence'].append(copy.deepcopy(p['evidence'][0])),['duplicate_evidence_id'])
create('neg-dangling','Нет исходного доказательства по ссылке','references',lambda p:add(p,C('dang1','sanction',BAN,ev='evd:missing')),['unknown_evidence_ref'])
create('neg-stale','Неактуальная версия как единственная опора verified','stale',lambda p:(imposed(p),p['evidence'][1].update(state='historical')),['verified_without_current_evidence','verified_sanction_without_authority'])
create('neg-tombstone','Удалённый материал остался действующим','stale',lambda p:(add(p,C('dead1','sanction',BAN)),p['evidence'][0].update(state='withdrawn')),['active_on_withdrawn_evidence'])
create('neg-conflict-draft','Черновик скрывает нерешённое противоречие','conflict',lambda p:(conflict_ok(p),p['decision'].update(state='draft')),['draft_unresolved_conflict','draft_without_verified_decision'])
create('neg-video-claim','Просмотр видео выдуман из заголовка','video',lambda p:add(p,C('video1','video_pointer',dict(kind='candidate',content_verified=True))),['schema_invalid'])
create('neg-locator','Источник с неверными смещениями','references',lambda p:p['evidence'][0].update(locator=dict(kind='text_span',digest=H('x'),start=8,end=3,field=None)),['invalid_locator'])
create('neg-news-noref','Интерес новости не обоснован','ranking',lambda p:p['news_reasons'].append(dict(axis='impact',weight_points=15,claim_refs=[],evidence_refs=[])),['unsupported_news_reason'])
create('neg-timeline-order','Временная шкала не отсортирована','replay',lambda p:(revoked(p),p['timeline'].reverse()),['timeline_out_of_order'])
create('neg-publish','Редакционный контракт пытается разрешить публикацию','boundary',lambda p:p.update(publication_ready=True),['schema_invalid'])
(HERE/'fixtures.json').write_text(json.dumps(dict(version='qa.case_v1.1',cases=cases),ensure_ascii=False,indent=2)+'\n')
print('Wrote',len(cases),'fixtures')
