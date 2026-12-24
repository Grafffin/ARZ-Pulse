"""Build an opt-in time-limited production pilot from exact deployed app.py.

This creates a local candidate only. No install, no SSH, no production writes.
It deliberately excludes unrelated branch preview routes.
"""
import argparse
import ast
import hashlib
import re
import time
from pathlib import Path
BASE_SHA="badebfb3f26d7441c333cb49b7ccf49855890cea3b198581ce5ef3c67f639c9e"
MARKER="# BEGIN GENERATED FORUM V7 SHADOW (build_embed.py)"
ANCHOR="def knowledge_forum_ingest(c,provider,tid,pid,rev,role,data,now):"
NEXT="def knowledge_forum_current(c,eid):"
def digest(b):return hashlib.sha256(b).hexdigest()
def make(base,branch,expires,now):
    if digest(base)!=BASE_SHA:raise ValueError("deployed_base_hash_mismatch")
    if type(expires) is not int or not now<expires<=now+86400:raise ValueError("invalid_pilot_expiry")
    b=base.decode("utf8");s=branch.decode("utf8")
    for text in (b,s):
        if text.count(ANCHOR)!=1 or text.count(NEXT)!=1:raise ValueError("ambiguous_ingest")
    if s.count(MARKER)!=1 or MARKER in b:raise ValueError("ambiguous_shadow")
    a=b.index(ANCHOR);z=b.index(NEXT,a);i=s.index(MARKER);j=s.index(NEXT,s.index(ANCHOR,i))
    fragment=s[i:j]
    old="return os.environ.get('ARZPULSE_FORUM_SHADOW_V7')=='local-shadow-v7'"
    if fragment.count(old)!=1:raise ValueError("unexpected_activation_flag")
    fragment=fragment.replace(old,f"return int(time.time()) < {expires} and os.environ.get('ARZPULSE_FORUM_SHADOW_V7','local-shadow-v7')=='local-shadow-v7'",1)
    candidate=b[:a]+fragment+b[z:]
    key="forum_knowledge=knowledge_forum_summary(c),stories="
    if candidate.count(key)!=1:raise ValueError("diagnostic_anchor_drift")
    candidate=candidate.replace(key,"forum_knowledge=knowledge_forum_summary(c),forum_shadow_v7=forum_shadow_v7_summary(c,now),stories=",1)
    ast.parse(candidate)
    if '/editorial-radar-v1-preview' in candidate and '/editorial-radar-v1-preview' not in b:raise ValueError("unrelated_preview")
    return candidate.encode("utf8")
def main():
    p=argparse.ArgumentParser();p.add_argument("--base",required=True,type=Path);p.add_argument("--branch",default=Path(__file__).resolve().parents[2]/"app.py",type=Path);p.add_argument("--output",required=True,type=Path);p.add_argument("--expires",required=True,type=int)
    a=p.parse_args()
    if a.output.exists():raise ValueError("output_exists_no_overwrite")
    data=make(a.base.read_bytes(),a.branch.read_bytes(),a.expires,int(time.time()))
    with a.output.open("xb") as f:f.write(data)
    print("PILOT_CANDIDATE",digest(data),len(data))
if __name__=="__main__":main()
