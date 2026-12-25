"""F11: retain exact claimed fixes from the current official listing.

An explicit version in the heading is a source statement, not an installed
game version. Neither a fixed verb nor a date proves actual implementation.
"""
import datetime as dt,hashlib,re
from .dependencies import digest,TOKEN
from .observed import _fact
from .patch_change_review import selected_claims,statement
from editorial_ui.notice_item_change import VERSION

TITLE_PREFIX=r"(?:Исправления и улучшения|Обновление|Исправления) от ([0-9]{2}\.[0-9]{2}\.[0-9]{4})"
TITLE_VERSION=re.compile(rf"{TITLE_PREFIX} (?:·|—|-) верси[яи] ({VERSION})(?: (?:→|->) ({VERSION}))?",re.I)
BARE_VERSION=re.compile(rf"(?:Патч|Срочное исправление) версии ({VERSION})(?: (?:→|->) ({VERSION}))?",re.I)

def title_version(title):
    if not isinstance(title,str) or not 1<=len(title)<=250:return None
    m=TITLE_VERSION.fullmatch(title)
    if m:
        try:dt.datetime.strptime(m[1],"%d.%m.%Y")
        except ValueError:return None
        a,b=m[2],m[3]
    else:
        m=BARE_VERSION.fullmatch(title)
        if not m:return None
        a,b=m[1],m[2]
    if b and a==b:return None
    return dict(before=a if b else None,after=b or a,modality="explicit_title_version_statement",verified=False)

def valid_version(v):
    return (v is None or isinstance(v,dict) and set(v)=={"before","after","modality","verified"} and v["modality"]=="explicit_title_version_statement"
            and v["verified"] is False and isinstance(v["after"],str) and re.fullmatch(VERSION,v["after"]) is not None
            and (v["before"] is None or isinstance(v["before"],str) and re.fullmatch(VERSION,v["before"]) is not None and v["before"]!=v["after"]))

def components(source,rows,version,title_hash):
    if not isinstance(title_hash,str) or not TOKEN.fullmatch(title_hash) or not valid_version(version):raise ValueError("invalid_fix_version_statement")
    fixed=[x for x in rows if x["action"]=="fixed"]
    pool=digest([source,rows,title_hash,version])
    selected=[];facts=[];version_ref=None
    for row in selected_claims(fixed):
        ref=digest([pool,row["source_hash"],row["offset"],"patch_fix_statement"])[:24]
        facts.append(_fact(ref,"patch_fix_statement",statement(row),source["url"],source["source_token"],source["effective_date"],"explicit_effective_date"))
        selected.append(dict(source_hash=row["source_hash"],evidence_ref=ref))
    if version is not None:
        text="В заголовке карточки указана версия: "+(version["before"]+" → " if version["before"] else "")+version["after"]+"."
        version_ref=digest([pool,"patch_fix_version"])[:24]
        facts.append(_fact(version_ref,"patch_fix_version",text,source["url"],source["source_token"],source["effective_date"],"explicit_effective_date"))
    return dict(schema="patch_fix_review.v1",source=source,title_hash=title_hash,version_claim=version,version_ref=version_ref,
                candidate_fix_count=len(fixed),selected=selected,implementation_verified=False,independent_confirmation=False,
                publication_ready=False,version_compatibility_verified=False),facts

def build_review(packet,patch):
    if not any(r["action"]=="fixed" for r in patch["candidate_rows"]):return None,[]
    title=packet.get("title")
    if not isinstance(title,str) or not 1<=len(title)<=250:raise ValueError("invalid_fix_title")
    return components(patch["source"],patch["candidate_rows"],title_version(title),hashlib.sha256(title.encode()).hexdigest())

def validate_review(card):
    review=card["patch_fix_review"];patch=card.get("patch_change_review")
    if not isinstance(review,dict) or not isinstance(patch,dict) or not any(r["action"]=="fixed" for r in patch["candidate_rows"]):raise ValueError("unbound_fix_review")
    expected,facts=components(patch["source"],patch["candidate_rows"],review.get("version_claim"),review.get("title_hash"))
    if review!=expected or type(review.get("candidate_fix_count")) is not int or any(review.get(k) is not False for k in ("implementation_verified","independent_confirmation","publication_ready","version_compatibility_verified")):
        raise ValueError("invalid_fix_review")
    if facts!=[f for f in card["facts"] if f["section"] in ("patch_fix_statement","patch_fix_version")]:raise ValueError("unbound_fix_facts")
    return review
