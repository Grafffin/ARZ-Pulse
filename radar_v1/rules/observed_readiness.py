"""Read-only admission matrix for actual normalized ingest snapshots.

This is not a detector or an importer of live observations into fixture
policies. It reports exactly which local rule prerequisites are missing on the
existing evidence. No transport, model, provider request or writes.
"""
from cases.brief.observed import read_event_card,read_story_card,_require_snapshot
from cases.brief.dependencies import digest

def _rule(code,refs=(),missing=(),state=None):
 return dict(rule=code,state=state or ("observed_partial" if refs else "blocked"),
             evidence_refs=sorted(set(refs)),missing=sorted(set(missing)),publication_ready=False)

def _base(card,rules):
 out=dict(schema="observed_rule_readiness.v1",kind=card["kind"],case_key=card["key"],revision=card["revision"],
          source_digest=card["digest"],rules=rules,fixture_policy_applied=False,authority_verified=False,publication_ready=False)
 out["digest"]=digest(out);return out

def read_auction_readiness(app,c,event_id,revision,now):
 _require_snapshot(c,now)
 card=read_event_card(app,c,event_id,revision,now)
 if not card or card["kind"]!="auction":return None
 packet=app.auction_editorial_packet(c,event_id,now)
 if not packet or packet["conflict"]:return None
 opening=[f["ref"] for f in card["facts"] if f["section"]=="opening"]
 result=[f["ref"] for f in card["facts"] if f["section"]=="result"]
 common=["lot_object_id_unverified","round_unverified","authority_unverified"]
 missing_open=common+["in_game_address_unverified","schedule_timezone_unverified","eligibility_unverified","rarity_unverified"]
 missing_result=common+["winner_game_id_unverified","ownership_not_inferred"]
 if not packet.get("opening"):missing_open.append("opening_statement_missing")
 if not packet.get("complete_fields"):missing_result.append("explicit_result_incomplete")
 if any(x.get("currency_symbol_unspecified") for x in packet.get("evidence",[])):missing_result.append("currency_type_unspecified")
 rules=[_rule("C01",opening,missing_open),_rule("C02",opening,common+["deadline_unverified","last_extension_unverified"]),
        _rule("C03",opening,common+["sequential_valid_bid_timestamps_missing"]),
        _rule("C04",result,missing_result),_rule("C05",(),common+["explicit_prior_round_or_cancellation_missing"])]
 return _base(card,rules)

def read_official_readiness(app,c,story_id,review_token,now):
 _require_snapshot(c,now)
 card=read_story_card(app,c,story_id,review_token,now)
 if not card or card["kind"]!="official_story":return None
 teasers=[f["ref"] for f in card["facts"] if f["section"]=="channel_promo_teaser_level"]
 conditions=[f["ref"] for f in card["facts"] if f["section"] in ("announced_start_date","announced_end_date","bonus_rule")]
 conflict=bool(card["conflicts"])
 state="conflict_review" if conflict else None
 return _base(card,[_rule("F01",teasers,["developer_role_unverified","media_observation_unverified"],state),
                    _rule("F03",conditions,["actual_event_execution_unverified","exact_scope_unverified"],state),
                    _rule("F05",(),["patchnote_individual_change_records_unavailable"],state)])
