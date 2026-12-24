"""Build a readable, self-contained forum V8 parser fragment for app.py.

The selected pure K1 + shadow adapter definitions remain canonical in cases/.
The production deployment whitelist can ship app.py alone; no new imports
from staging-only folders. Generation changes only marked block.
"""
import argparse
import ast
import hashlib
from pathlib import Path
import textwrap

ROOT=Path(__file__).resolve().parents[2]
START="# BEGIN GENERATED FORUM V8 SHADOW (build_embed.py)"
END="# END GENERATED FORUM V8 SHADOW"
K1_NAMES=set("_quote_intervals MAX_BODY PII REPORTED_HEADING".split())
ADAPTER_NAMES=set("VERSION ROLES MAX_FACTS UNSAFE CORRECTION_CONTEXT GREETING RULES COMPILED SANCTION _segments _kind extract compare".split())

def blocks(path,names):
    s=path.read_text(encoding="utf8");lines=s.splitlines(keepends=True);found=set();parts=[]
    for node in ast.parse(s).body:
        n=node.name if isinstance(node,ast.FunctionDef) else node.targets[0].id if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) else None
        if n in names:
            if n in found:raise ValueError("duplicate_definition:"+n)
            found.add(n);parts.append("".join(lines[node.lineno-1:node.end_lineno]).rstrip())
    if found!=names:raise ValueError("missing_definition:"+",".join(sorted(names-found)))
    return "\n\n".join(parts)

def generate():
    k1=blocks(ROOT/"cases/decisions/__init__.py",K1_NAMES)
    adapter=blocks(ROOT/"cases/decisions/candidate_v8.py",ADAPTER_NAMES)
    body="import copy, hashlib, re\nfrom bisect import bisect_left\n\n"+k1+"\n\n"+adapter
    digest=hashlib.sha256(body.encode()).hexdigest()
    result=START+"\n# Canonical selected-source SHA256: "+digest+"\ndef _forum_v8_embedded():\n if hasattr(_forum_v8_embedded,'_cache'):return _forum_v8_embedded._cache\n"+textwrap.indent(body," ")+"\n _forum_v8_embedded._cache=(compare,VERSION)\n return _forum_v8_embedded._cache\n"+END
    ast.parse(result)
    return result

def build(app,check=False):
    s=app.read_text(encoding="utf8");frag=generate()
    if START in s:
        if s.count(START)!=1 or s.count(END)!=1:raise ValueError("ambiguous_block")
        a=s.index(START);b=s.index(END)+len(END);new=s[:a]+frag+s[b:]
    else:
        if END in s or s.count("def forum_shadow_v8_enabled():")!=1:raise ValueError("missing_anchor")
        new=s.replace("def forum_shadow_v8_enabled():",frag+"\n\ndef forum_shadow_v8_enabled():",1)
    ast.parse(new)
    if check:
        if new!=s:raise SystemExit("V8_EMBED_DRIFT")
    elif new!=s:
        tmp=app.with_suffix(".v8.tmp");tmp.write_text(new,encoding="utf8");tmp.replace(app)
    print("V8_EMBED_OK",hashlib.sha256(frag.encode()).hexdigest())

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--app",type=Path,default=ROOT/"app.py");p.add_argument("--check",action="store_true")
    a=p.parse_args();build(a.app,a.check)
