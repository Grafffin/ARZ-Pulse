#!/usr/bin/env python3
"""Read an existing weekly audit; no source calls or production writes.
Separates exact references, lexical leads, and observation timestamp quality.
"""
import collections,datetime,json,re,sys
from urllib.parse import urlsplit,parse_qs
DAY=86400
GENERIC=set("аризона arizona rp samp игра игрок игроки игрока сервер серверах новая новый новое новые этого этот день сегодня вчера завтра скоро совсем рублей миллиардов миллиарды миллиард млрд цена стоимость было были можно имеет получить получит получат итоги розыгрыш розыгрыша набор бонус видео ролик обзор топовые предметы предметов игровых обновление правило правила аукцион открытие онлайн мобильный третий".split())
VIDEO=re.compile(r"[A-Za-z0-9_-]{11}")
CLOCK=re.compile(r"(?<!\d)([01]?\d|2[0-3])[:\-]([0-5]\d)(?!\d)")
EVENT_FAMILIES={"server_open":(r"(?i)откры\w*",r"(?i)сервер\w*"),"auction":(r"(?i)аукцион\w*",r"(?i)ставк\w*|продан\w*|бизнес\w*"),"update":(r"(?i)обновлен\w*|патч\w*|фикс\w*",r"(?i)игр\w*|сервер\w*")}

def video_id(url):
    if not isinstance(url,str):return None
    try:
        u=urlsplit(url)
        if u.scheme!="https" or u.username or u.password or u.port is not None:return None
    except ValueError:return None
    host=(u.hostname or "").lower();parts=u.path.strip("/").split("/")
    if host=="youtu.be" and len(parts)==1:v=parts[0]
    elif host in ("youtube.com","www.youtube.com","m.youtube.com"):
        if u.path=="/watch":
            vals=parse_qs(u.query).get("v",[])
            v=vals[0] if len(vals)==1 else ""
        elif len(parts)==2 and parts[0] in ("shorts","live","embed"):v=parts[1]
        else:return None
    else:return None
    return v if VIDEO.fullmatch(v) else None

def observation(candidate,benchmark_ts):
    t=candidate.get("observed_by_ts")
    if type(t) is not int:return "unknown"
    kind=candidate.get("retained_kind")
    if kind=="external_metadata":return "observed_before" if t<benchmark_ts else "observed_late_or_same"
    if kind=="archive":return "archive_proxy_before" if t<benchmark_ts else "archive_proxy_late_or_same"
    return "unknown"

def fresh(candidate,benchmark_ts):
    t=candidate.get("published_ts")
    if type(t) is not int:return None
    if candidate.get("date_precision")=="day":
        # Day-only time must be entirely before the benchmark for strict precedence.
        if t+DAY>benchmark_ts:return None
    elif candidate.get("date_precision")!="exact":return None
    return 0<benchmark_ts-t<=7*DAY

def anchors(c):
    return sorted({str(x).casefold() for x in c.get("shared_terms",[]) if isinstance(x,str) and len(x)>=3 and not x.isdigit() and x.casefold() not in GENERIC})

def structured_match(benchmark,candidate):
    """Two independent slots plus one uncommon shared entity; still a lead, not fact."""
    a=benchmark.get("excerpt") or "";b=candidate.get("excerpt") or ""
    if not anchors(candidate):return None
    times_a={(int(x),int(y)) for x,y in CLOCK.findall(a)}
    times_b={(int(x),int(y)) for x,y in CLOCK.findall(b)}
    common=times_a&times_b
    if not common:return None
    for name,patterns in EVENT_FAMILIES.items():
        if all(re.search(p,a) and re.search(p,b) for p in patterns):
            return {"family":name,"clock_slots":[f"{h:02d}:{m:02d}" for h,m in sorted(common)]}
    return None

def diagnose(report):
    cases=report.get("cases")
    if not isinstance(cases,list) or not 0<len(cases)<=1000:raise ValueError("bounded audit cases")
    counts=collections.Counter(); exact_times=collections.Counter(); possible=[]
    for row in cases:
        ts=row["published_ts"]
        if type(ts) is not int:raise ValueError("benchmark timestamp")
        counts["total"]+=1
        counts["retained_"+str(row.get("own_retained_kind") or "missing")]+=1
        direct=row.get("exact_nonbenchmark_citations",[])
        lex=row.get("lexical_candidates",[])
        if direct:
            counts["exact_ref_cases"]+=1
            times={observation(x,ts) for x in direct}
            for timing in times:exact_times[timing]+=1
            if "observed_before" in times:counts["exact_observed_before_cases"]+=1
        if lex:counts["any_lexical_cases"]+=1
        near=[];before=[]
        for c in lex:
            timing=observation(c,ts)
            if timing in ("observed_before","archive_proxy_before"):
                before.append(c)
                structured=structured_match(row,c)
                if fresh(c,ts) is True and (len(anchors(c))>=2 or structured):
                    near.append(dict(url=c["source_url"],timing=timing,anchors=anchors(c),structured_slots=structured,published_ts=c.get("published_ts"),observed_by_ts=c.get("observed_by_ts")))
        if before:
            counts["lexical_pre_or_proxy_cases"]+=1
            if all(fresh(x,ts) is False for x in before):counts["only_stale_pre_candidates"]+=1
        if near:
            counts["fresh_pre_lexical_lead_cases"]+=1
            possible.append(dict(benchmark_url=row["benchmark_url"],lead_candidates=near))
    return {"method":"weekly_replay_diagnose_v2","counts":dict(counts),"exact_timing_cases":dict(exact_times),"potential_pre_leads":possible,
            "archive_extra":report.get("archived_public_unique_extra"),"hot_rows":report.get("hot_public_rows"),
            "provider_requests":0,"model_calls":0,"production_writes":0,"publication_ready":False}

def main():
    if len(sys.argv)!=2:raise SystemExit("usage: script existing-report.json")
    with open(sys.argv[1],encoding="utf-8") as f:r=json.load(f)
    print(json.dumps(diagnose(r),ensure_ascii=False))
if __name__=="__main__":main()
