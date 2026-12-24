"""P52–P53 deterministic internal template, exact references per sentence.

No free model prose, no claims of authority from a complaint, no publication.
"""
from datetime import datetime,timezone
from .dependencies import digest,dependency_map

def _date(value):
    if type(value) is not int or not 0<value<4102444800:raise ValueError("date_required")
    return datetime.fromtimestamp(value,timezone.utc).isoformat()

def _amount(value,currency):
    if type(value) is not int or value<=0 or currency not in ("SA$","VC$","AZ"):raise ValueError("amount_or_currency_unknown")
    return f"{value:,}".replace(","," ")+" "+currency

def _sentence(text,refs,modality,tokens):
    if not isinstance(text,str) or not text or not refs or any(r not in tokens for r in refs):raise ValueError("sentence_evidence_missing")
    return dict(text=text,refs=sorted(set(refs)),source_tokens=sorted({tokens[r] for r in refs}),modality=modality)

def build(kind,card,*,tokens=None):
    if kind not in ("complaint","official","auction") or not isinstance(card,dict) or card.get("publication_ready") is not False:raise ValueError("private_card_required")
    rows=[];missing=[];blocked=False
    if kind=="complaint":
        deps=dependency_map(card)
        source={f["ref"]:f["source_token"] for f in card["facts"]}
        if card["state"]=="conflict_review" or card["review_checks"]:
            blocked=True;missing=["resolve_conflict"]
        else:
            for f in card["facts"][:6]:
                if f["status"]!="source_statement_only" or f["source_token"] not in deps["source_tokens"]:raise ValueError("unbound_statement")
                rows.append(_sentence(f["attributed_text"],[f["ref"]],"attributed_statement",source))
            if not rows:missing=["direct_statement_missing"]
        base=deps["projection_token"]
    else:
        if not isinstance(tokens,dict) or any(not isinstance(k,str) or not isinstance(v,str) or len(v)!=64 for k,v in tokens.items()):raise ValueError("typed_fixture_tokens_required")
        fields=card.get("field_refs",{})
        source_tokens=card.get("source_tokens",{})
        if any(tokens.get(k)!=v for k,v in source_tokens.items()):raise ValueError("fixture_source_revision_stale")
        base=digest([card,tokens])
        if card.get("state") in ("conflict","cancelled"):
            blocked=True;missing=["resolve_conflict_or_cancelled"]
        elif kind=="official":
            if card.get("state")=="started" and card.get("start") is not None and fields.get("started"):
                rows.append(_sentence("В официальном сообщении объявлен запуск на "+_date(card["start"])+".",[fields["started"],fields["start"]],"source_reports_started",tokens))
            elif card.get("start") is not None:
                rows.append(_sentence("В объявлении указано начало "+_date(card["start"])+".",[fields["start"]],"announced_not_executed",tokens))
            else:missing.append("start_unknown")
            if card.get("level"):
                cond=card["level"];operator="не ниже" if cond["op"]==">=" else "выше"
                rows.append(_sentence("В текущих условиях указан уровень "+operator+" "+str(cond["value"])+".",[fields["level"]],"announced_condition",tokens))
            if card.get("end") is not None:rows.append(_sentence("Объявлен срок окончания "+_date(card["end"])+".",[fields["end"]],"announced_deadline",tokens))
        elif kind=="auction":
            cur=card["currency"]
            rows.append(_sentence("Начальная цена лота: "+_amount(card["start_price"],cur)+".",[fields["opening"]],"announced_starting_price",tokens))
            if card.get("state")=="result_observed":
                rows.append(_sentence("В сообщении об итогах указана сумма "+_amount(card["result_amount"],cur)+".",[fields["result"]],"reported_result_not_ownership",tokens))
                rows.append(_sentence("Передача и владение не подтверждены.",[fields["result"]],"explicit_unknown",tokens))
            elif card.get("latest_valid_bid") is not None:missing.append("final_result_unknown")
    out=dict(schema="local_sentence_plan.v1",kind=kind,base=base,state="blocked" if blocked else "research_summary" if rows else "watch",
             sentences=[] if blocked else rows,missing=missing,publication_ready=False,model_used=False)
    out["digest"]=digest(out)
    return out

def still_valid(previous,kind,card,*,tokens=None):
    try:return previous==build(kind,card,tokens=tokens)
    except (ValueError,TypeError,KeyError):return False
