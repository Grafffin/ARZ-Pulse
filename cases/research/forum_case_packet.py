"""Build review-only evidence packets from already fetched forum gateway reports.

No provider/model calls, no production writes. Exact source URLs and source claims
remain distinct from verified outcomes. A case group is a research candidate, not
an identity or adjudication. Input reports stay in their authorized storage.
"""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
from .forum_gateway_review import normalize, canonical

SCHEMA = "forum_evidence_packet.v1"
MAX_REPORT_BYTES = 8 * 1024 * 1024
MAX_REPORTS = 8
MAX_CASES = 8
MAX_EXCERPTS = 12
MAX_EXCERPT = 300
PRIVATE = re.compile(
    r"(?i)(?:https?://|www\.|@|\b(?:телефон|паспорт|снилс|дата рождения|год рождения|возраст|"
    r"настоящее имя|реальное имя|меня зовут|мне\s+\d{1,3}\s*(?:лет|года?|годик)|фамилия|личн(?:ый|ые|ая) контакт|"
    r"средство связи|для связи|в личк\w*|в лс|discord|телеграм|вконтакте|whatsapp|email|"
    r"пароль|токен|скрытый текст|accountid|uid)\b|"
    r"\b(?:\+?7|8)[ -]?\d{3}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}\b|"
    r"\[\d{3,}\]|\b(?:account|аккаунт)\s*(?:id|номер|№)\s*[:=]?\s*\d+)"
)
FORM = re.compile(r"(?i)^\s*(?:\d+\.\s*)?(?:ваш игровой ник|игровой ник администратора|игровой ник нарушителя|тип жалобы|скриншот выдачи наказания)\b")
CAUSE = re.compile(r"(?i)^\s*Причина(?: наказания)?\s*:\s*(.{1,100})$")
DATE = re.compile(r"(?i)^\s*Дата выдачи наказания\s*:\s*(.{1,60})$")
SHA = re.compile(r"[0-9a-f]{64}\Z")

def stamp(v):
    return v if type(v) is int and 1 <= v <= 4102444800 else None

def clean_line(s):
    if not isinstance(s, str) or not s.strip() or len(s) > MAX_EXCERPT or PRIVATE.search(s):
        return None
    return " ".join(s.split())

def evidence_lines(lines):
    if not isinstance(lines,list):
        return []
    result=[]
    for line in lines[:24]:
        c=clean_line(line)
        if c and not FORM.search(c) and c not in result:
            result.append(c)
        if len(result)>=MAX_EXCERPTS:
            break
    return result

def explicit_field(lines, regex):
    values=[]
    for line in lines[:24] if isinstance(lines,list) else []:
        c=clean_line(line)
        m=regex.fullmatch(c) if c else None
        if m and m.group(1) not in values:
            values.append(m.group(1))
    return values[0] if len(values)==1 else None

def report_from_bytes(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_REPORT_BYTES:
        raise ValueError("report_size")
    r=json.loads(raw)
    if not isinstance(r,dict) or r.get("status")!="complete" or not stamp(r.get("finished")):
        raise ValueError("report_not_complete")
    if not isinstance(r.get("results"),list) or len(r["results"])>64:
        raise ValueError("report_results")
    return r,hashlib.sha256(raw).hexdigest()

def one_case(case, observed_at, digest):
    n=normalize(case)
    if n.get("status") not in ("research","wait_for_reply") or not SHA.fullmatch(digest):
        raise ValueError("case_scope")
    tid=n["thread_id"]
    original=case["original"]
    raw_lines=original.get("game_excerpts",[])
    # Preserve the exact observed game-only reason and claimed date, without
    # promoting either into independent ground truth.
    reason=explicit_field(raw_lines,CAUSE)
    claimed_date=explicit_field(raw_lines,DATE)
    original_ref=n["source_url"]
    observations=[{"kind":"complaint_statement","source_url":original_ref,
        "published":stamp(case.get("date")),"observed":observed_at,
        "report_sha256":digest,"excerpts":evidence_lines(raw_lines),
        "claimed_reason":reason,"claimed_sanction_date":claimed_date,
        "authority_verified":False,"execution_verified":False}]
    seen={original_ref}
    for post in case.get("posts",[])[:12]:
        if not isinstance(post,dict):continue
        url=canonical(post.get("url"),tid)
        if not url or url in seen:continue
        seen.add(url)
        excerpts=evidence_lines(post.get("game_excerpts",[]))
        observations.append({"kind":"forum_reply","source_url":url,
            "published":stamp(post.get("date")),"observed":observed_at,
            "report_sha256":digest,"excerpts":excerpts,
            "body_state":"visible_game_excerpt" if excerpts else "no_extracted_game_excerpt",
            "authority_verified":False,"execution_verified":False})
    coverage=case.get("reply_fetch_coverage")
    # V3 explicit coverage vs V2 edge coverage. Neither proves availability
    # of all forum content outside the received representation.
    if isinstance(coverage,dict) and all(type(coverage.get(k)) is int and 0<=coverage[k]<=1000 for k in ("ids_seen","selected","fetched")):
        counts={k:coverage[k] for k in ("ids_seen","selected","fetched")}
        full=coverage.get("complete") is True and counts["ids_seen"]==counts["selected"]==counts["fetched"]==len(observations)-1
        reply_coverage={"mode":"v3_reported","complete_in_report":full,**counts}
    else:
        reply_coverage={"mode":"v2_edge_report","complete_in_report":None,"fetched":len(observations)-1}
    return {"thread_id":tid,"server":n["server"],"game_subject_as_claimed":n["game_roles"].get("subject"),
        "role_conflicts":n["role_conflicts"],"closed_as_observed":n["closed"],
        "prefix_as_observed":clean_line(n["prefix_as_observed"]),
        "claimed_reason":reason,"claimed_sanction_date":claimed_date,
        "observation_at":observed_at,"report_sha256":digest,"reply_coverage":reply_coverage,
        "observations":observations,"publication_ready":False}

def packet(report_pairs, case_ids):
    if not 1<=len(report_pairs)<=MAX_REPORTS or not 1<=len(case_ids)<=MAX_CASES or len(set(case_ids))!=len(case_ids):
        raise ValueError("packet_bounds")
    wanted=set(case_ids)
    latest={}
    for report,digest in report_pairs:
        ts=stamp(report.get("finished"))
        if ts is None:raise ValueError("report_date")
        for case in report.get("results",[]):
            if not isinstance(case,dict) or case.get("stage")!="case" or case.get("thread_id") not in wanted:
                continue
            x=one_case(case,ts,digest);tid=x["thread_id"]
            prior=latest.get(tid)
            if prior is not None and prior["server"]!=x["server"]:
                raise ValueError("scope_conflict")
            if prior is None or x["observation_at"]>prior["observation_at"]:
                latest[tid]=x
            elif x["observation_at"]==prior["observation_at"] and x!=prior:
                raise ValueError("revision_conflict")
    if set(latest)!=wanted:raise ValueError("missing_cases")
    cases=sorted(latest.values(),key=lambda x:(x["observations"][0]["published"] is None,x["observations"][0]["published"] or 0,x["thread_id"]))
    # Multi-case review packet requires explicit same-server game subject.
    if len(cases)>1:
        scopes={(x["server"],(x["game_subject_as_claimed"] or "").casefold()) for x in cases}
        if len(scopes)!=1 or not next(iter(scopes))[1] or any(x["role_conflicts"] for x in cases):
            raise ValueError("unestablished_game_scope")
    dates=sorted({x["claimed_sanction_date"] for x in cases if x["claimed_sanction_date"]})
    reasons=sorted({x["claimed_reason"] for x in cases if x["claimed_reason"]},key=str.casefold)
    conflicts=[]
    if len(dates)>1:conflicts.append({"kind":"claimed_sanction_dates_differ","values":dates})
    if len({x.casefold() for x in reasons})>1:conflicts.append({"kind":"claimed_reasons_differ","values":reasons})
    timeline=sorted([dict(o,thread_id=c["thread_id"]) for c in cases for o in c["observations"]],
        key=lambda o:(o["published"] is None,o["published"] or 0,o["source_url"]))
    return {"schema":SCHEMA,"state":"research_draft","server":cases[0]["server"],
        "thread_ids":[c["thread_id"] for c in cases],
        "group_basis":"same_explicit_game_subject_and_server_candidate" if len(cases)>1 else "single_exact_thread",
        "same_sanction_verified":False,"case_summaries":[{k:v for k,v in c.items() if k!="observations"} for c in cases],
        "timeline":timeline,"conflicts":conflicts,
        "unknowns":["actual_in_game_execution","reply_authority","independent_sanction_evidence","complete_context_outside_selected_threads"],
        "publication_ready":False}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report",action="append",required=True,type=Path)
    ap.add_argument("--thread",action="append",required=True)
    a=ap.parse_args()
    pairs=[report_from_bytes(p.read_bytes()) for p in a.report]
    print(json.dumps(packet(pairs,a.thread),ensure_ascii=False,indent=2))

if __name__=="__main__":main()
