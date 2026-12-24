"""B2 pure verifier for observed public game-event links (not source access)."""
import copy
import re

MAX_TIME = 4102444800
MAX_REV = 2**31-1
MAX_RELATION_AGE = 28*86400
MAX_EVENT_GAP = 30*86400
REF_KEYS = {"source_id","message_id","revision"}
SOURCE_ID = re.compile(r"[a-z][a-z0-9_.:-]{2,127}")
EVIDENCE_ID = re.compile(r"evd:[a-z0-9_-]{3,64}")
NUMBER = r"[1-9][0-9]{0,19}"
YT = re.compile(r"https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})")
FORUM = re.compile(r"https://forum\.arizona-rp\.com/threads/("+NUMBER+r")/(?:post-("+NUMBER+r"))?")
POST = re.compile(r"https://forum\.arizona-rp\.com/posts/("+NUMBER+r")/")
TG = re.compile(r"https://t\.me/([a-z][a-z0-9_]{3,31})/([1-9][0-9]{0,9})")
HELP = re.compile(r"https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+")
RECORD_FIELDS = {"signal","platform","url","enabled","public","current","source_scope"}
OBS_FIELDS = {"kind","source","target","source_url","citation_url","evidence_ref","checked_at","verifier_state","source_scope","target_scope"}
PLATFORMS = {"youtube","forum","telegram","official_help"}
KINDS = {"youtube_forum_citation","youtube_official_citation","telegram_direct_reply","telegram_forum_citation","editorial_tg_pointer","repost","similar_text","same_nickname","possible_link"}
EXACT_KINDS = {"youtube_forum_citation","youtube_official_citation","telegram_direct_reply","telegram_forum_citation"}
RESERVED_TG = {"joinchat","share","login","proxy","socks","addstickers","addemoji","iv","boost","giftcode"}


def _int(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def _id(v,rx):
    return isinstance(v,str) and rx.fullmatch(v) is not None


def _ref_valid(ref):
    return (isinstance(ref,dict) and set(ref)==REF_KEYS and _id(ref["source_id"],SOURCE_ID)
            and isinstance(ref["message_id"],str) and 1<=len(ref["message_id"])<=128
            and _int(ref["revision"],1,MAX_REV))


def _ref(record):
    return {k:record["signal"][k] for k in REF_KEYS}


def _canonical(platform,url):
    if not isinstance(url,str) or len(url)>512:
        return None
    if platform=="youtube":
        m=YT.fullmatch(url)
        return ("youtube",m[1]) if m else None
    if platform=="forum":
        m=FORUM.fullmatch(url)
        if m:return ("forum",m[1],m[2])
        m=POST.fullmatch(url)
        return ("forum_post",m[1]) if m else None
    if platform=="telegram":
        m=TG.fullmatch(url)
        if m and m[1] not in RESERVED_TG and int(m[2])<=MAX_REV:
            return ("telegram",m[1],m[2])
    if platform=="official_help":
        m=HELP.fullmatch(url)
        if m:return ("official_help",m[1])
    return None


def _server(s):
    return (isinstance(s,dict) and set(s)=={"world","key"} and s["world"] in ("pc","mobile")
            and isinstance(s["key"],str) and 1<=len(s["key"])<=64)


def _record(record):
    if not isinstance(record,dict) or set(record)!=RECORD_FIELDS:
        return False
    if not isinstance(record["platform"],str) or record["platform"] not in PLATFORMS or not _id(record["source_scope"],SOURCE_ID):
        return False
    if any(type(record[k]) is not bool for k in ("enabled","public","current")):
        return False
    s=record["signal"]
    if not isinstance(s,dict) or set(s)!={"schema_version","source_id","message_id","revision","status","published_at","observed_at","server","evidence_refs","origin_group","hype_score","modality","text_hash"}:
        return False
    if s["schema_version"]!="signal.v1" or not _ref_valid(_ref(record)):
        return False
    if s["status"] not in ("active","edited","deleted") or not _int(s["observed_at"],0,MAX_TIME):
        return False
    if s["published_at"] is not None and not _int(s["published_at"],0,s["observed_at"]):
        return False
    if s["server"] is not None and not _server(s["server"]):
        return False
    if s["hype_score"] is not None and not _int(s["hype_score"],0,100):
        return False
    if s["text_hash"] is not None and not _id(s["text_hash"],re.compile(r"[a-f0-9]{64}")):
        return False
    if s["modality"] not in ("reported","allegation","opinion","announcement","correction","reference","unknown"):
        return False
    if s["origin_group"] is not None and not _id(s["origin_group"],SOURCE_ID):
        return False
    refs=s["evidence_refs"]
    if not isinstance(refs,list) or len(refs)>40 or not all(_id(x,EVIDENCE_ID) for x in refs) or len(set(refs))!=len(refs):
        return False
    if s["status"]=="deleted" and (refs or s["text_hash"] is not None or s["hype_score"] is not None):
        return False
    ident=_canonical(record["platform"],record["url"])
    if ident is None:
        return False
    # message_id namespaces: the source-native record uses remote video ID,
    # TG message ID, forum topic or post ID, official article ID respectively.
    if ident[0]=="telegram":
        return s["message_id"]==ident[2]
    if ident[0]=="forum":
        return s["message_id"]==(ident[2] or ident[1])
    # Forum post-only URL does not establish a thread/scope and is a candidate only.
    return s["message_id"]==ident[1]


def _result(status,reason,*,reach=False,merge=None):
    return {"status":status,"reason":reason,"reach_only":reach,"independent_confirmation":False,
            "claim_verified":False,"publication_ready":False,"merge_args":merge}


def verify_source_link(source,target,observation,*,now):
    """Return eligible B1 args or explicit candidate/blocked reason.

    Inputs are trusted normalized source-native fixtures from an already observed
    current public record index. This is not an authenticity or URL fetch oracle.
    """
    if not _int(now,0,MAX_TIME):return _result("blocked","invalid_clock")
    if not _record(source) or not _record(target):return _result("blocked","invalid_record")
    if not isinstance(observation,dict) or set(observation)!=OBS_FIELDS:
        return _result("blocked","invalid_observation")
    o=observation
    if not isinstance(o["kind"],str) or o["kind"] not in KINDS or not _ref_valid(o["source"]) or not _ref_valid(o["target"]):
        return _result("blocked","invalid_observation")
    s,t=source["signal"],target["signal"]
    if _ref(source)==_ref(target) or (s["source_id"],s["message_id"])==(t["source_id"],t["message_id"]):
        return _result("blocked","self_reference")
    if not source["enabled"] or not target["enabled"]:
        return _result("blocked","disabled_source")
    if not source["public"] or not target["public"]:
        return _result("blocked","not_public")
    if not source["current"] or not target["current"] or s["status"]=="deleted" or t["status"]=="deleted":
        return _result("blocked","not_current")
    if o["source"]!=_ref(source) or o["target"]!=_ref(target):
        return _result("blocked","revision_mismatch")
    if o["source_scope"]!=source["source_scope"] or o["target_scope"]!=target["source_scope"]:
        return _result("blocked","source_scope_mismatch")
    if not _int(o["checked_at"],0,now) or o["checked_at"]<s["observed_at"] or o["checked_at"]<t["observed_at"]:
        return _result("blocked","invalid_observation_time")
    if now-o["checked_at"]>MAX_RELATION_AGE:
        return _result("blocked","stale_relation")
    if s["server"] is None or t["server"] is None:
        return _result("candidate","unknown_server")
    if s["server"]!=t["server"]:
        return _result("blocked","server_mismatch")
    if s["published_at"] is None or t["published_at"] is None:
        return _result("candidate","unknown_publication_time")
    if abs(s["published_at"]-t["published_at"])>MAX_EVENT_GAP:
        return _result("candidate","outside_event_window")
    if o["kind"] in {"similar_text","same_nickname","possible_link"}:
        return _result("candidate","heuristic_not_proof")
    if o["kind"]=="editorial_tg_pointer":
        # Existing manual pointer attests editorial selection, not a source-native event relation.
        return _result("candidate","manual_editorial_pointer")
    if o["kind"]=="repost":
        return _result("candidate","repost_reach_only",reach=True)
    if o["verifier_state"]!="verified_current":
        return _result("candidate","verifier_not_current")
    if o["source_url"]!=source["url"]:
        return _result("blocked","source_url_mismatch")
    if not _id(o["evidence_ref"],EVIDENCE_ID) or o["evidence_ref"] not in s["evidence_refs"]:
        return _result("blocked","missing_source_citation_evidence")
    if o["citation_url"]!=target["url"]:
        # A thread citation is not interchangeable with a specific reply.
        return _result("candidate","target_url_not_exact")
    src_id,dst_id=_canonical(source["platform"],source["url"]),_canonical(target["platform"],target["url"])
    kind=o["kind"]
    if kind=="youtube_forum_citation":
        if source["platform"]!="youtube" or target["platform"]!="forum":
            return _result("blocked","invalid_platform_pair")
        if dst_id[0]!="forum":
            return _result("candidate","post_thread_unbound")
    elif kind=="youtube_official_citation":
        official_tg=target["platform"]=="telegram" and dst_id[1]=="arizona_rpcom"
        if source["platform"]!="youtube" or not (target["platform"]=="official_help" or official_tg):
            return _result("blocked","invalid_platform_pair")
    elif kind=="telegram_forum_citation":
        if source["platform"]!="telegram" or target["platform"]!="forum":
            return _result("blocked","invalid_platform_pair")
        if dst_id[0]!="forum":
            return _result("candidate","post_thread_unbound")
    elif kind=="telegram_direct_reply":
        if source["platform"]!="telegram" or target["platform"]!="telegram":
            return _result("blocked","invalid_platform_pair")
        if src_id[1]!=dst_id[1] or source["source_scope"]!=target["source_scope"] or s["source_id"]!=t["source_id"]:
            return _result("blocked","cross_channel_reply")
        if int(src_id[2])<=int(dst_id[2]) or s["published_at"]<t["published_at"]:
            return _result("blocked","invalid_reply_direction")
    else:
        return _result("candidate","unsupported_relation")
    same_origin=s["origin_group"] is not None and s["origin_group"]==t["origin_group"]
    return _result("eligible","exact_source_native_relation",reach=same_origin,
                   merge={"left":copy.deepcopy(o["source"]),"right":copy.deepcopy(o["target"]),
                          "relationship":"native_reply" if kind=="telegram_direct_reply" else "native_link",
                          "evidence_refs":[o["evidence_ref"]],"verified":True,"now":now})
