"""Combine authorized ASR keyword and local E5 suggestions; explicit review, clip and selected transfer."""
import argparse, getpass, json, math, re, tempfile
from pathlib import Path
from job_review import load_job
import video_radar
import upload_review
MODEL_ID="intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3"
METHODS={"lexical","semantic"}

def read_small(path,limit=131072):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:raise ValueError("invalid review file")
    return json.loads(path.read_text(encoding="utf-8"))

def valid_span(start,end,duration,maximum=90):
    return type(start) in (float,int) and type(end) in (float,int) and math.isfinite(start) and math.isfinite(end) and 0<=start<end<=duration+.001 and end-start<=maximum

def semantic_candidates(sidecar,base):
    if not isinstance(sidecar,dict) or set(sidecar)!={"version","model","rights","input_sha256","duration","windows","candidates","elapsed_seconds","status"} or sidecar["version"]!="0.1" or sidecar["model"]!=MODEL_ID or sidecar["status"]!="requires_human_review":
        raise ValueError("invalid semantic output")
    if any(sidecar[k]!=base[k] for k in ("input_sha256","duration","rights")):
        raise ValueError("semantic output belongs to another recording")
    if type(sidecar["windows"]) is not int or not 0<=sidecar["windows"]<=250000 or not isinstance(sidecar["candidates"],list) or len(sidecar["candidates"])>100:
        raise ValueError("invalid semantic candidate count")
    result=[]
    for h in sidecar["candidates"]:
        if not isinstance(h,dict) or set(h)!={"start","end","topic","positive_similarity","negative_similarity","margin","low_confidence","status"} or not isinstance(h["topic"],str) or h["topic"] not in video_radar.TOPICS or h["status"]!="requires_review" or type(h["low_confidence"]) is not bool or not valid_span(h["start"],h["end"],base["duration"],35.1):
            raise ValueError("invalid semantic candidate")
        if not all(type(h[k]) in (float,int) and math.isfinite(h[k]) and -1.001<=h[k]<=1.001 for k in ("positive_similarity","negative_similarity")) or type(h["margin"]) not in (int,float) or not math.isfinite(h["margin"]) or not 0<h["margin"]<=2.001 or abs(h["margin"]-(h["positive_similarity"]-h["negative_similarity"]))>.001:
            raise ValueError("invalid similarity")
        result.append(dict(start=h["start"],end=h["end"],topics=[h["topic"]],low_confidence=h["low_confidence"],methods=["semantic"],semantic_margin=h["margin"],lexical_ids=[]))
    return result

def overlap(a,b):
    return max(0,min(a["end"],b["end"])-max(a["start"],b["start"]))/min(a["end"]-a["start"],b["end"]-b["start"])

def align(h,words,duration):
    start,end=h["start"],h["end"]
    first=[w["start"] for w in words if w["start"]<=start<w["end"]]
    last=[w["end"] for w in words if w["start"]<end<=w["end"]]
    h["start"]=round(max(0,min([start,*first])-.08),3)
    h["end"]=round(min(duration,max([end,*last])+.08),3)
    if not valid_span(h["start"],h["end"],duration):raise ValueError("aligned interval invalid")
    return h

def merge(base,semantic,words,limit=30):
    if type(limit) is not int or not 1<=limit<=100:raise ValueError("invalid candidate cap")
    lex=[dict(start=h["start"],end=h["end"],topics=h["topics"],low_confidence=h["low_confidence"],methods=["lexical"],semantic_margin=None,lexical_ids=[h["id"]]) for h in base["candidates"]]
    result=[]
    for h in sorted(semantic,key=lambda v:(-v["semantic_margin"],v["start"])):
        h=dict(h)
        matches=[l for l in lex if set(l["topics"])&set(h["topics"]) and overlap(l,h)>=.5 and max(l["end"],h["end"])-min(l["start"],h["start"])<=45]
        if matches:
            l=max(matches,key=lambda l:overlap(l,h));lex.remove(l)
            h.update(start=min(h["start"],l["start"]),end=max(h["end"],l["end"]),topics=sorted(set(h["topics"]+l["topics"])),low_confidence=h["low_confidence"] or l["low_confidence"],methods=["lexical","semantic"],lexical_ids=l["lexical_ids"])
        result.append(h)
    result.extend(lex)
    # Match labels + overlapping time; keep one proposal rather than duplicate clips.
    kept=[]
    for h in sorted(result,key=lambda v:(-len(v["methods"]),-(v["semantic_margin"] or 0),v["start"])):
        h=align(dict(h),words,base["duration"])
        if any(set(h["topics"])&set(k["topics"]) and overlap(h,k)>.7 for k in kept):continue
        h["id"]=len(kept)+1;h["status"]="requires_review";kept.append(h)
        if len(kept)>=limit:break
    return kept

def build(root,job,output,semantic_path=None,model=None,threads=2,limit=30):
    row,manifest,base=load_job(root,job,verify_source=True)
    words_file=manifest.parent/"words.json"
    words=video_radar.validate_words(read_small(words_file,64*1024**2),base["duration"])
    if semantic_path is None:
        if model is None:raise ValueError("provide local semantic output or local model")
        from semantic_review import review
        with tempfile.TemporaryDirectory(prefix="arzpulse-semantic-") as work:
            temp=Path(work)/"semantic.json"
            review(root,job,model,temp,threads,limit)
            semantic=semantic_candidates(read_small(temp),base)
    else:semantic=semantic_candidates(read_small(semantic_path),base)
    candidates=merge(base,semantic,words,limit)
    bundle={k:base[k] for k in ("rights","input_sha256","duration")}
    bundle.update(version="0.1",job_id=job,source=row["source"],status="requires_human_review",candidates=candidates)
    video_radar.write_json(Path(output),bundle)
    return dict(total=len(candidates),semantic=len(semantic),lexical=len(base["candidates"]),both=sum(len(x["methods"])==2 for x in candidates))

def load_bundle(root,job,path):
    row,_,base=load_job(root,job,verify_source=True)
    b=read_small(path)
    if not isinstance(b,dict) or set(b)!={"version","job_id","source","rights","input_sha256","duration","status","candidates"} or b["version"]!="0.1" or b["status"]!="requires_human_review" or b["job_id"]!=job or b["source"]!=row["source"] or any(b[k]!=base[k] for k in ("rights","input_sha256","duration")):
        raise ValueError("bundle identity mismatch")
    if not isinstance(b["candidates"],list) or len(b["candidates"])>100:raise ValueError("invalid candidate count")
    seen=set()
    for c in b["candidates"]:
        if not isinstance(c,dict) or set(c)!={"id","start","end","topics","low_confidence","methods","semantic_margin","lexical_ids","status"} or c["status"]!="requires_review" or type(c["id"]) is not int or c["id"]<1 or c["id"] in seen or not valid_span(c["start"],c["end"],b["duration"]) or type(c["low_confidence"]) is not bool:
            raise ValueError("invalid candidate")
        if not isinstance(c["topics"],list) or not 1<=len(c["topics"])<=8 or any(not isinstance(t,str) or t not in video_radar.TOPICS for t in c["topics"]):
            raise ValueError("invalid topic")
        if not isinstance(c["methods"],list) or not c["methods"] or len(c["methods"])>2 or any(not isinstance(m,str) or m not in METHODS for m in c["methods"]) or len(set(c["methods"]))!=len(c["methods"]):
            raise ValueError("invalid method")
        if not isinstance(c["lexical_ids"],list) or len(c["lexical_ids"])>100 or any(type(x) is not int or x not in {v["id"] for v in base["candidates"]} for x in c["lexical_ids"]):
            raise ValueError("invalid lexical references")
        if bool(c["lexical_ids"])!=("lexical" in c["methods"]):raise ValueError("lexical method mismatch")
        margin=c["semantic_margin"]
        if ("semantic" in c["methods"] and (type(margin) not in (float,int) or not math.isfinite(margin) or not 0<margin<=2.001)) or ("semantic" not in c["methods"] and margin is not None):
            raise ValueError("invalid semantic margin")
        seen.add(c["id"])
    return row,b

def selected_manifest(bundle,ids):
    if not isinstance(ids,list) or not 1<=len(ids)<=30 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("explicit selected IDs required")
    found={x["id"]:x for x in bundle["candidates"]}
    if any(i not in found for i in ids):raise ValueError("unknown candidate")
    out={k:bundle[k] for k in ("rights","input_sha256","duration")}
    out.update(version="0.1",candidates=[{k:found[i][k] for k in ("id","start","end","topics","low_confidence")} for i in ids])
    return out

def export_selected(root,job,bundle_path,candidate,output,confirmed,clip=video_radar.clip):
    if confirmed is not True:raise ValueError("explicit rights confirmation required")
    row,bundle=load_bundle(root,job,bundle_path)
    manifest=selected_manifest(bundle,[candidate])
    with tempfile.TemporaryDirectory(prefix="arzpulse-selected-") as work:
        path=Path(work)/"review.json";video_radar.write_json(path,manifest)
        return clip(Path(row["path"]),path,candidate,Path(output))

def transfer_selected(root,job,bundle_path,ids,origin,revision,token,confirmed,send=upload_review.upload):
    if confirmed is not True:raise ValueError("explicit rights confirmation required")
    if type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError("invalid revision")
    row,bundle=load_bundle(root,job,bundle_path)
    m=re.fullmatch(r'(youtube):([A-Za-z0-9_-]{11})|(rutube):([a-f0-9]{32})',row["source"])
    if not m:raise ValueError("local-only jobs cannot be uploaded")
    provider,remote=(m[1],m[2]) if m[1] else (m[3],m[4])
    return send(origin,token,provider,remote,revision,selected_manifest(bundle,ids))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--job",required=True)
    sub=p.add_subparsers(dest="action",required=True)
    b=sub.add_parser("build");b.add_argument("output",type=Path);source=b.add_mutually_exclusive_group(required=True);source.add_argument("--semantic",type=Path);source.add_argument("--model",type=Path);b.add_argument("--threads",type=int,default=2)
    v=sub.add_parser("preview");v.add_argument("bundle",type=Path)
    c=sub.add_parser("clip");c.add_argument("bundle",type=Path);c.add_argument("id",type=int);c.add_argument("output",type=Path);c.add_argument("--confirm-rights",action="store_true")
    u=sub.add_parser("upload");u.add_argument("bundle",type=Path);u.add_argument("ids",type=int,nargs="+");u.add_argument("--url",required=True);u.add_argument("--revision",type=int,required=True);u.add_argument("--confirm-rights",action="store_true")
    a=p.parse_args()
    if a.action=="build":ret=build(a.root,a.job,a.output,a.semantic,a.model,a.threads)
    elif a.action=="preview":ret=load_bundle(a.root,a.job,a.bundle)[1]
    elif a.action=="clip":ret=export_selected(a.root,a.job,a.bundle,a.id,a.output,a.confirm_rights)
    else:
        if not a.confirm_rights:p.error("--confirm-rights is required")
        ret=transfer_selected(a.root,a.job,a.bundle,a.ids,a.url,a.revision,getpass.getpass("Worker token: "),True)
    print(json.dumps(ret,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
