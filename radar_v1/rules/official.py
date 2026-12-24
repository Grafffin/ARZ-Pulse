"""F01/F03/F05: typed fictional official notices, one story per stable key."""
from collections import defaultdict
from cases.brief.dependencies import digest
KINDS={"teaser","announcement","started","correction","patchnote","rule_change"}
FIELDS={"story_id","revision","scope","kind","date","start","end","level","changes","source_ref","mode","digest"}
def official_story(rows,*,now,player_level=None):
    if not isinstance(rows,list) or len(rows)>100 or type(now) is not int:raise ValueError("bounded_official_fixture")
    groups=defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_notice")
        if r["kind"] not in KINDS or type(r["revision"]) is not int or r["revision"]<1 or type(r["date"]) is not int or not 0<r["date"]<=now:continue
        if not all(isinstance(r[k],str) and 0<len(r[k])<=100 for k in ("story_id","scope","source_ref")):continue
        if any(r[k] is not None and (type(r[k]) is not int or r[k]<=0) for k in ("start","end")) or r["start"] and r["end"] and r["end"]<=r["start"]:continue
        level=r["level"]
        if level is not None and (not isinstance(level,dict) or set(level)!={"op","value"} or level["op"] not in (">",">=") or type(level["value"]) is not int or level["value"]<0):continue
        if not isinstance(r["changes"],list) or len(r["changes"])>20 or any(not isinstance(x,dict) or set(x)!={"id","impact","source_ref"} or type(x["impact"]) is not int or not 0<=x["impact"]<=100 for x in r["changes"]):continue
        groups[(r["story_id"],r["scope"])].append(r)
    out=[]
    for (story,scope),items in sorted(groups.items()):
        byrev=defaultdict(list)
        for r in items:byrev[r["revision"]].append(r)
        history=[]
        for rev in sorted(byrev):
            versions=byrev[rev]
            if any(r!=versions[0] for r in versions):history=[];break
            history.append(versions[0])
        if not history:
            out.append(dict(story_id=story,scope=scope,state="conflict",publication_ready=False));continue
        last=history[-1]
        previous=None;level=None;start=None;end=None;started=False;changes={};field_refs={}
        for r in history:
            if r["kind"]=="correction":previous=level
            if r["level"] is not None:level=r["level"];field_refs["level"]=r["source_ref"]
            if r["start"] is not None:start=r["start"];field_refs["start"]=r["source_ref"]
            if r["end"] is not None:end=r["end"];field_refs["end"]=r["source_ref"]
            if r["kind"]=="started":started=True;field_refs["started"]=r["source_ref"]
            if r["kind"] in ("patchnote","rule_change"):
                for x in r["changes"]:changes[x["id"]]=x
        state="teaser" if last["kind"]=="teaser" and not start else "started" if started and start is not None and start<=now and (end is None or now<end) else "ended" if end is not None and now>=end else "announced"
        if last["kind"] in ("patchnote","rule_change"):state=last["kind"]
        def eligible(cond):
            if cond is None or type(player_level) is not int:return None
            return player_level>=cond["value"] if cond["op"]==">=" else player_level>cond["value"]
        out.append(dict(story_id=story,scope=scope,state=state,revision=last["revision"],source_ref=last["source_ref"],
                        start=start,end=end,level=level,eligible=eligible(level),previous_eligible=eligible(previous),
                        correction=last["kind"]=="correction",reminder_key=None if state!="announced" or start is None or start<=now else digest([story,scope,last["revision"],start]),
                        changes=sorted(changes.values(),key=lambda x:(-x["impact"],x["id"]))[:4],
                        history_refs=[r["source_ref"] for r in history],source_tokens={r["source_ref"]:r["digest"] for r in history},field_refs=field_refs,reward_issued_verified=False,publication_ready=False))
    return out
