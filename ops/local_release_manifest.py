"""P60 candidate code manifest only, never production installer."""
from pathlib import Path
import hashlib,json,argparse
ROOT_FILES=("app.py","panel_ui.py","radar.py","semantic.py","ocr.py")
PACKAGES=("cases","events","signals","radar_v1","quality","storage","editorial_ui")
SCHEMAS=("case_v1.schema.json","event_v1.schema.json","signal_v1.schema.json","signal_engagement_v1.schema.json")
FLAGS={"ARZPULSE_EDITORIAL_WORKSPACE":False,"ARZPULSE_COMPLAINT_V1_PREVIEW":False,"ARZPULSE_CASEV1_PREVIEW":False,"ARZPULSE_RADAR_V1_PREVIEW":False,"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":False,"ARZPULSE_OBSERVED_QUEUE_PREVIEW":False}

def manifest(root):
    root=Path(root).resolve();files=[]
    paths=[root/p for p in ROOT_FILES]+[root/"contracts"/p for p in SCHEMAS]
    for package in PACKAGES:
        paths.extend(p for p in (root/package).rglob("*.py") if "__pycache__" not in p.parts)
    for p in sorted(set(paths)):
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):raise ValueError("invalid_candidate_path")
        raw=p.read_bytes()
        files.append(dict(path=p.relative_to(root).as_posix(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    if not all(any(r["path"].startswith(pkg+"/") for r in files) for pkg in PACKAGES):raise ValueError("missing_runtime_package")
    return dict(schema="local_candidate_manifest.v1",kind="source_code_only",files=files,flags_default_off=FLAGS,
                requires_separately_reviewed_runtime_config=True,production_deploy_authorized=False,
                excludes=["data","keys","session","database","logs","user media","runtime environment secrets"])

def verify(root,expected):
    return manifest(root)==expected

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.write_text(json.dumps(manifest(a.root),ensure_ascii=False,indent=2)+"\n")
