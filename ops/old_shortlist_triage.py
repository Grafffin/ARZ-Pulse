#!/usr/bin/env python3
"""Local editorial lead triage for existing public audit excerpts.
No training, model, source request, personal profiling or publication.
Lexical classification is only a research queue. Keep unknowns instead of inventing facts.
"""
import collections,json,re,sys
OTHER=re.compile(r"(?i)\b(?:majestic\s*rp|россия\s*онлайн|матр[её]шк\w*|hassle\s*online|mta\s*province)\b")
ADJACENT=re.compile(r"(?i)\b(?:родин[аы]\s*онлайн|rodina\s*rp)\b")
ARZ=re.compile(r"(?i)\b(?:arizona|аризон\w*|arz|prescott|vice\s+city|space|drake|scottdale|faraway)\b")
FOOTER=re.compile(r"(?i)\s*(?:мы\s+в\s+вк\b|предложить\s+(?:пост|новость)\b|написать\s+редактору\b).*$",re.S)
BAN=re.compile(r"(?i)\b(?:бан(?:а|е|у|ом|ы|ов|ить|ит|ят|или)?|(?:за|раз)бан(?:ил(?:а|и)?|ить|ят|ен\w*|а|у)?|блокиров\w*|заблокир\w*|разблокир\w*|наказан\w*|мут(?:а|е|ом|ов|ить|или)?)\b")
COMPLAINT=re.compile(r"(?i)\b(?:жалоб\w*|апелляц\w*|чсп|чс|выговор\w*)\b")
ADMIN_CHANGE=re.compile(r"(?i)(?:\b(?:куратор|администратор|руководител\w*|губернатор|лидер)\w*\b.{0,100}\bснят\w*\b|\bснял\w*\b.{0,100}\b(?:куратор|администратор|руководител\w*|губернатор|лидер)\w*\b)")
RULE=re.compile(r"(?i)(?:\bправил\w*\b.{0,160}\b(?:ранее|теперь|измен\w*|расшир\w*|запрет\w*)\b|\b(?:будут|станут)\s+банить\b.{0,200}\bранее\b)")
ACTION=re.compile(r"(?i)\b(?:снят\w*|потерял\w*|изъял\w*|забрал\w*|забанил\w*|заблокировал\w*|разбанил\w*|разблокировал\w*|продан\w*|продали|купили|выключен\w*|вышел|запустил\w*|появится|добавят|исправил\w*|отменил\w*|закроют|начали|будут\s+банить)\b")
UPDATE_ACTION=re.compile(r"(?i)\b(?:выключен\w*|вышел|вышла|вышло|запустил\w*|появил\w*|появится|добав\w*|исправил\w*|починил\w*|обновил\w*|отключил\w*)\b")
AUCTION=re.compile(r"(?i)\bаукцион\w*\b")
AMOUNT=re.compile(r"(?i)(?:\d[\d .OoОо]*\s*(?:млрд|миллиард\w*|триллион\w*)|пол\s+триллион\w*)")
UPDATE=re.compile(r"(?i)\b(?:обновлен\w*|патч\w*|фикс\w*|лаунчер\w*|launcher|ивент\w*)\b")
PROMO=re.compile(r"(?i)\b(?:заходи|забирай|раздава\w*|розыгрыш\w*|призов\w*|призовой|подпиш\w*)\b|^\W*\d+\s+место\s*:")
REQUEST_COMPLAINT=re.compile(r"(?i)\b(?:напишите|пишите|пишите\s+пж|подавайте)\b.{0,80}\bжалоб\w*\b")
VAGUE=re.compile(r"(?i)\b(?:самое\s+время|помните|этот\s+тип|там\s+короче)\b")

def evaluate(record):
    if record.get("source_kind")!="verified_public_broadcast":return {"lane":"exclude","reason":"not_verified_public"}
    original=record.get("source_statement_excerpt") or ""
    if not isinstance(original,str):return {"lane":"hold","reason":"no_text"}
    text=FOOTER.sub("",original).strip()
    if not text:return {"lane":"hold","reason":"only_navigation"}
    scope="other_project" if OTHER.search(text) and not ARZ.search(text) else "adjacent_project" if ADJACENT.search(text) and not ARZ.search(text) else "explicit_arizona" if ARZ.search(text) else "unspecified_game"
    if scope=="other_project":return {"lane":"separate","reason":"other_project","scope":scope,"topics":[]}
    topics=[]
    if BAN.search(text):topics.append("sanction")
    if COMPLAINT.search(text) or ADMIN_CHANGE.search(text):topics.append("complaint")
    if AUCTION.search(text) and AMOUNT.search(text):topics.append("property")
    if UPDATE.search(text):topics.append("game_event")
    if REQUEST_COMPLAINT.search(text):return {"lane":"hold","reason":"request_not_event","scope":scope,"topics":[]}
    if RULE.search(text):return {"lane":"research","reason":"rule_change_claim","scope":scope,"topics":["rule_change",*topics]}
    if text.endswith(":") or VAGUE.search(text):return {"lane":"context","reason":"incomplete_or_vague","scope":scope,"topics":topics}
    if ACTION.search(text) and AUCTION.search(text) and AMOUNT.search(text):
        return {"lane":"research","reason":"auction_outcome_claim","scope":scope,"topics":["property"]}
    if ACTION.search(text) and (BAN.search(text) or COMPLAINT.search(text) or ADMIN_CHANGE.search(text)):
        return {"lane":"research","reason":"sanction_or_admin_claim","scope":scope,"topics":topics}
    if any(UPDATE_ACTION.search(part) and UPDATE.search(part) for part in re.split(r"(?<!\d)\.(?!\d)|[!?\n]+",text)):
        return {"lane":"research","reason":"update_or_service_claim","scope":scope,"topics":topics}
    if PROMO.search(text):return {"lane":"context","reason":"promo_or_reward_needs_event_context","scope":scope,"topics":topics}
    if not topics:return {"lane":"hold","reason":"no_concrete_game_event","scope":scope,"topics":[]}
    return {"lane":"context","reason":"needs_original_context","scope":scope,"topics":topics}

SERVER=re.compile(r"(?i)\b(prescott|vice\s+city|space|drake|scottdale|faraway)\b")
GROUP_ANCHORS={
 "sanction_or_admin_claim":[(r"(?i)\bкуратор\w*\b","curator"),(r"(?i)\bчсп\b","chsp"),(r"(?i)\bимуществ\w*\b","property"),(r"(?i)\bснят\w*\b","removal")],
 "auction_outcome_claim":[(r"(?i)\bаукцион\s+контейнеров\b","container_auction"),(r"(?i)\bпол\s+триллион\w*\b|\b5[0oо]{2}\s+миллиард\w*\b","500b_amount")]
}
def related_suggestions(rows,triage):
    """Pair-level lead routing only: no merge or independent-source assertion."""
    out=[]
    for i,a in enumerate(triage):
        if a["lane"]!="research" or a["reason"] not in GROUP_ANCHORS:continue
        ta=rows[i].get("source_statement_excerpt") or ""
        sa={x.casefold() for x in SERVER.findall(ta)}
        if len(sa)!=1:continue
        for j in range(i+1,len(triage)):
            b=triage[j]
            if b["lane"]!="research" or b["reason"]!=a["reason"]:continue
            tb=rows[j].get("source_statement_excerpt") or ""
            if {x.casefold() for x in SERVER.findall(tb)}!=sa:continue
            pa=rows[i].get("published_ts");pb=rows[j].get("published_ts")
            if type(pa) is not int or type(pb) is not int or abs(pa-pb)>86400:continue
            anchors=[name for pat,name in GROUP_ANCHORS[a["reason"]] if re.search(pat,ta) and re.search(pat,tb)]
            required=3 if a["reason"]=="sanction_or_admin_claim" else 2
            if len(anchors)<required:continue
            out.append({"left":a["url"],"right":b["url"],"server":next(iter(sa)),"anchors":anchors,"relation":"possible_same_game_event","corroborated":False,"independence":"unknown"})
    return out

def replay(report):
    rows=report["telegram_public"]["shortlist"]
    if not isinstance(rows,list) or len(rows)>1000:raise ValueError("bounded shortlist")
    out=[]
    for r in rows:
        x=evaluate(r);x.update(url=r["url"],old_topics=r.get("topics",[]),old_score=r.get("lexical_score"),publication_ready=False)
        out.append(x)
    return {"method":"old_shortlist_triage_v1","reviewed":len(out),"lanes":dict(collections.Counter(x["lane"] for x in out)),
            "reasons":dict(collections.Counter(x["reason"] for x in out)),"cases":out,"related_leads":related_suggestions(rows,out),
            "provider_calls":0,"model_calls":0,"production_writes":0,"publication_ready":False}

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("usage: existing_audit.json")
    with open(sys.argv[1],encoding="utf-8") as f:d=json.load(f)
    print(json.dumps(replay(d),ensure_ascii=False))
