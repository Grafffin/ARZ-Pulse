"""Deterministic source-only candidate pack; no deployment/credentials/config.
Only manifest-pinned files, default-off flags, and new staging directory.
"""
from pathlib import Path,PurePosixPath
import hashlib,json,os,tempfile,zipfile,stat,argparse,io
from ops.local_release_manifest import verify
MANIFEST="candidate-manifest.json"
MAX_FILES=500;MAX_BYTES=16*1024*1024
def sha(data):return hashlib.sha256(data).hexdigest()
def safe_path(v):
 if not isinstance(v,str) or not v or "\\" in v or ":" in v or "\x00" in v:return False
 p=PurePosixPath(v)
 return not p.is_absolute() and all(x not in (".","..") for x in v.split("/")) and p.as_posix()==v
def _manifest(m):
 if not isinstance(m,dict) or m.get("schema")!="local_candidate_manifest.v1" or m.get("kind")!="source_code_only" or m.get("production_deploy_authorized") is not False or m.get("requires_separately_reviewed_runtime_config") is not True:raise ValueError("invalid_manifest")
 flags=m.get("flags_default_off")
 if not isinstance(flags,dict) or not flags or any(v is not False for v in flags.values()):raise ValueError("flags_must_be_off")
 files=m.get("files")
 if not isinstance(files,list) or not 1<=len(files)<=MAX_FILES:raise ValueError("manifest_file_count")
 seen=set();total=0
 for x in files:
  if not isinstance(x,dict) or set(x)!={"path","bytes","sha256"} or not safe_path(x["path"]) or x["path"]==MANIFEST or x["path"] in seen or type(x["bytes"]) is not int or x["bytes"]<0 or not isinstance(x["sha256"],str) or len(x["sha256"])!=64 or any(ch not in "0123456789abcdef" for ch in x["sha256"]):raise ValueError("invalid_file_entry")
  path=x["path"]
  if not (path in ("app.py","panel_ui.py","radar.py","semantic.py","ocr.py") or path.startswith(("cases/","events/","signals/","radar_v1/","quality/","storage/","editorial_ui/")) and path.endswith(".py") or path.startswith("contracts/") and path.endswith(".schema.json")):raise ValueError("non_source_file")
  seen.add(path);total+=x["bytes"]
 if total>MAX_BYTES:raise ValueError("manifest_total_size")
 return {x["path"]:x for x in files}
def _zip_write(z,path,data):
 i=zipfile.ZipInfo(path,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=(stat.S_IFREG|0o644)<<16;i.compress_type=zipfile.ZIP_DEFLATED
 z.writestr(i,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
def build(root,manifest_path,output):
 root=Path(root).resolve();output=Path(output)
 if output.exists() or output.is_symlink():raise FileExistsError("candidate_output_exists")
 m=json.loads(Path(manifest_path).read_text());files=_manifest(m)
 if not verify(root,m):raise ValueError("local_manifest_mismatch")
 output.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(prefix=".candidate-",suffix=".zip",dir=output.parent);os.close(fd);tmp=Path(tmp)
 try:
  with zipfile.ZipFile(tmp,"w") as z:
   _zip_write(z,MANIFEST,(json.dumps(m,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
   for p,x in sorted(files.items()):
    path=root/p
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):raise ValueError("source_path_changed")
    data=path.read_bytes()
    if len(data)!=x["bytes"] or sha(data)!=x["sha256"]:raise ValueError("source_changed")
    _zip_write(z,p,data)
  result=check(tmp)
  # Link, not replace: no silent overwrite even on race.
  os.link(tmp,output)
  return result
 finally:tmp.unlink(missing_ok=True)
def _read_archive(path):
 p=Path(path)
 if not p.is_file() or p.is_symlink() or p.stat().st_size>MAX_BYTES:raise ValueError("invalid_candidate_archive")
 data=p.read_bytes()
 if len(data)>MAX_BYTES:raise ValueError("invalid_candidate_archive")
 return data
def _check_bytes(data):
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  infos=z.infolist();names=[x.filename for x in infos]
  if len(infos)>MAX_FILES+1 or len(set(names))!=len(names) or MANIFEST not in names or any(not safe_path(x.filename) or x.is_dir() or stat.S_ISLNK(x.external_attr>>16) or x.file_size<0 or x.file_size>MAX_BYTES for x in infos):raise ValueError("invalid_archive_entries")
  if z.getinfo(MANIFEST).file_size>1024*1024:raise ValueError("manifest_too_large")
  m=json.loads(z.read(MANIFEST));files=_manifest(m)
  if set(names)!={MANIFEST,*files}:raise ValueError("archive_manifest_entries")
  for name,x in files.items():
   if z.getinfo(name).file_size!=x["bytes"] or sha(z.read(name))!=x["sha256"]:raise ValueError("archive_file_mismatch")
 return dict(kind="source_code_only",files=len(files),uncompressed_bytes=sum(x["bytes"] for x in files.values()),archive_bytes=len(data),archive_sha256=sha(data),flags_default_off=m["flags_default_off"],production_deploy_authorized=False)
def check(path):return _check_bytes(_read_archive(path))
def stage(path,destination):
 archive=_read_archive(path);info=_check_bytes(archive);destination=Path(destination)
 if destination.exists() or destination.is_symlink():raise FileExistsError("staging_destination_exists")
 # Create a unique new staging dir; never copy onto game, service or original.
 destination.mkdir(parents=False)
 with zipfile.ZipFile(io.BytesIO(archive)) as z:
  m=json.loads(z.read(MANIFEST))
  for name,x in sorted(_manifest(m).items()):
   data=z.read(name)
   if sha(data)!=x["sha256"]:raise ValueError("archive_changed")
   p=destination/name;p.parent.mkdir(parents=True,exist_ok=True)
   with p.open("xb") as f:f.write(data)
  (destination/MANIFEST).write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n")
 return info
if __name__=="__main__":
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True)
 b=sub.add_parser("build");b.add_argument("--root",required=True);b.add_argument("--manifest",required=True);b.add_argument("--out",required=True)
 v=sub.add_parser("check");v.add_argument("archive")
 t=sub.add_parser("stage");t.add_argument("archive");t.add_argument("destination")
 a=p.parse_args()
 result=build(a.root,a.manifest,a.out) if a.cmd=="build" else check(a.archive) if a.cmd=="check" else stage(a.archive,a.destination)
 print(json.dumps(result,ensure_ascii=False,indent=2))
