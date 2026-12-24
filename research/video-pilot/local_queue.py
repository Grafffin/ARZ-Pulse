"""Private local ASR job queue; no acquisition of third-party videos or network."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
import psutil
import video_radar

MIB=1024**2
MAX_JOB_BYTES=2*1024**3
MAX_JOB_SECONDS=3600
MAX_JOBS=100
MIN_FREE=2*1024**3
MAX_CACHE=2*1024**3
MAX_RSS=2*1024**3
MIN_RAM=2304*MIB
LEASE=2*3600
MAX_ATTEMPTS=3

class Queue:
    def __init__(self,root):
        self.root=Path(root).resolve()
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.results=self.root/"results";self.results.mkdir(mode=0o700,exist_ok=True)
        if not self.results.resolve().is_relative_to(self.root):raise ValueError("invalid results directory")
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, source TEXT, hash TEXT,
              path TEXT, rights TEXT, state TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
              due INTEGER DEFAULT 0, lease INTEGER DEFAULT 0, error TEXT DEFAULT '', result TEXT DEFAULT '',
              peak_rss INTEGER DEFAULT 0, UNIQUE(source,hash))""")
            c.execute("""CREATE TABLE IF NOT EXISTS combined_jobs(job TEXT PRIMARY KEY,state TEXT NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 0,due INTEGER NOT NULL DEFAULT 0,lease INTEGER NOT NULL DEFAULT 0,
              result TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '',peak_rss INTEGER NOT NULL DEFAULT 0)""")
    def db(self):
        c=sqlite3.connect(self.root/"jobs.sqlite",timeout=10)
        c.row_factory=sqlite3.Row
        return c
    def enqueue(self,source,path,rights):
        if not re.fullmatch(r"(?:rutube:[a-f0-9]{32}|youtube:[A-Za-z0-9_-]{11}|local:[A-Za-z0-9_-]{1,80})",source):
            raise ValueError("invalid source reference")
        if rights not in ("owner","permission"):raise ValueError("authorization required")
        p=Path(path).resolve(strict=True)
        if not p.is_file() or p.stat().st_size>MAX_JOB_BYTES:raise ValueError("input size")
        duration,_=video_radar.probe(p)
        if duration>MAX_JOB_SECONDS:raise ValueError("input exceeds 60 minutes")
        digest=video_radar.sha(p)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT id,state FROM jobs WHERE source=? AND hash=?",(source,digest)).fetchone()
            if old:
                if old["state"]=="cancelled":raise ValueError("job cancelled; explicit new authorization needed")
                return old["id"]
            if c.execute("SELECT count(*) FROM jobs WHERE state IN ('pending','running','retry')").fetchone()[0]>=MAX_JOBS:raise ValueError("queue full")
            ident=uuid.uuid4().hex;c.execute("INSERT INTO jobs(id,source,hash,path,rights) VALUES(?,?,?,?,?)",(ident,source,digest,str(p),rights))
        return ident
    def claim(self,now):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""UPDATE jobs SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'retry' END,
                       lease=0,error='expired_lease',due=? WHERE state='running' AND lease<=?""",(MAX_ATTEMPTS,now,now))
            c.execute("UPDATE jobs SET state='cancelled',lease=0 WHERE state='cancelling' AND lease<=?",(now,))
            c.execute("UPDATE combined_jobs SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'retry' END,lease=0,error='expired_lease',due=? WHERE state='running' AND lease<=?",(MAX_ATTEMPTS,now,now))
            if c.execute("SELECT 1 FROM jobs WHERE state IN ('running','cancelling')").fetchone() or c.execute("SELECT 1 FROM combined_jobs WHERE state='running'").fetchone():return None
            row=c.execute("SELECT * FROM jobs WHERE state IN ('pending','retry') AND due<=? ORDER BY due,id LIMIT 1",(now,)).fetchone()
            if not row:return None
            c.execute("UPDATE jobs SET state='running',attempts=attempts+1,lease=? WHERE id=?",(now+LEASE,row["id"]))
            return dict(row,attempts=row["attempts"]+1)
    def state(self,ident):
        with self.db() as c:
            return c.execute("SELECT state FROM jobs WHERE id=?",(ident,)).fetchone()[0]
    def finish(self,job,error="",result="",peak=0,pause=False):
        now=int(time.time())
        if not error:state="done"
        elif pause:state="retry"
        else:state="failed" if job["attempts"]>=MAX_ATTEMPTS else "retry"
        with self.db() as c:
            c.execute("UPDATE jobs SET state='cancelled',lease=0 WHERE id=? AND state='cancelling' AND attempts=?",(job['id'],job['attempts']))
            c.execute("""UPDATE jobs SET state=?,attempts=?,due=?,lease=0,error=?,result=?,peak_rss=?
                       WHERE id=? AND state='running' AND attempts=?""",
                (state,job["attempts"]-int(pause),now+min(300,30*2**job["attempts"]),error,result,peak,job["id"],job["attempts"]))
    def cancel(self,ident):
        # No source deletion. Running worker checks cancellation every 0.5s.
        with self.db() as c:
            if not c.execute("UPDATE jobs SET state=CASE WHEN state='running' THEN 'cancelling' ELSE 'cancelled' END WHERE id=? AND state IN ('pending','retry','running')",(ident,)).rowcount:
                raise ValueError("job not pending or running")
    def status(self):
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT id,source,state,attempts,due,error,peak_rss,result FROM jobs ORDER BY rowid DESC LIMIT 100")]
    def resource_ok(self):
        if shutil.disk_usage(self.root).free<MIN_FREE or psutil.virtual_memory().available<MIN_RAM:return False
        size=sum(p.stat().st_size for p in self.results.rglob('*') if p.is_file())
        return size<MAX_CACHE

def kill_tree(proc):
    try:
        children=psutil.Process(proc.pid).children(recursive=True)
        for child in children:
            try:child.kill()
            except psutil.NoSuchProcess:pass
    except psutil.NoSuchProcess:pass
    if proc.poll() is None:proc.kill()
    proc.wait(timeout=10)

def tree_rss(pid):
    try:
        proc=psutil.Process(pid);total=proc.memory_info().rss
        for child in proc.children(recursive=True):
            try:total+=child.memory_info().rss
            except psutil.NoSuchProcess:pass
        return total
    except psutil.NoSuchProcess:return 0

def safe_cleanup(queue,out):
    if out.exists() and out.resolve().is_relative_to(queue.results.resolve()) and re.fullmatch("[a-f0-9]{32}-[0-9]+",out.name):
        shutil.rmtree(out)

def tick(queue,model,threads=2,runner=subprocess.Popen):
    if not queue.resource_ok():return "resources_paused"
    job=queue.claim(int(time.time()))
    if not job:return "idle"
    out=queue.results/(job["id"]+"-"+str(job["attempts"]))
    peak=0;proc=None;err="";pause=False
    try:
        path=Path(job["path"])
        if not path.is_file() or path.stat().st_size>MAX_JOB_BYTES or video_radar.sha(path)!=job["hash"]:raise ValueError("source_changed")
        if queue.state(job["id"])!="running":
            queue.finish(job,'cancelled');return "cancelled"
        env={**os.environ,"HF_HUB_OFFLINE":"1","HF_HUB_DISABLE_TELEMETRY":"1","OMP_NUM_THREADS":"1"}
        args=[sys.executable,str(Path(video_radar.__file__).resolve()),"scan",str(path),str(out),"--rights",job["rights"],"--model",str(model),"--threads",str(max(1,min(threads,4)))]
        proc=runner(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
        try:
            child=psutil.Process(proc.pid)
            child.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else max(10,child.nice()))
        except (psutil.Error,OSError):pass
        deadline=time.monotonic()+LEASE-60
        while proc.poll() is None:
            peak=max(peak,tree_rss(proc.pid))
            if queue.state(job["id"])!="running":err="cancelled";break
            if peak>MAX_RSS:err="rss_limit";break
            if psutil.virtual_memory().available<768*MIB or shutil.disk_usage(queue.root).free<MIN_FREE:err="resource_pressure";pause=True;break
            if time.monotonic()>deadline:err="timeout";break
            time.sleep(.5)
        if err:kill_tree(proc)
        elif proc.returncode!=0:err="worker_failed"
        else:
            review=json.loads((out/"review.json").read_text(encoding="utf-8"))
            if review["input_sha256"]!=job["hash"] or review["rights"]!=job["rights"]:raise ValueError("result_mismatch")
            # Write a compact transfer manifest only; no paths/transcript, kept local.
            manifest={k:review[k] for k in ("version","rights","input_sha256","duration")}
            manifest["candidates"]=[{k:h[k] for k in ("id","start","end","topics","low_confidence")} for h in review["candidates"]]
            (out/"panel-review.json").write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
    except (OSError,ValueError,KeyError,psutil.Error,subprocess.SubprocessError) as e:
        if proc and proc.poll() is None:kill_tree(proc)
        err="worker_validation_failed"
    if err or queue.state(job["id"])!="running":
        safe_cleanup(queue,out)
        queue.finish(job,err or "cancelled",peak=peak,pause=pause)
        return err or "cancelled"
    queue.finish(job,result=str(out/"panel-review.json"),peak=peak)
    if queue.state(job["id"])!="done":safe_cleanup(queue,out);return "cancelled"
    return "done"

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True)
    s=p.add_subparsers(dest="cmd",required=True)
    e=s.add_parser("enqueue");e.add_argument("source");e.add_argument("file",type=Path);e.add_argument("--rights",choices=["owner","permission"],required=True)
    w=s.add_parser("work");w.add_argument("--model",type=Path,required=True);w.add_argument("--threads",type=int,default=2);w.add_argument("--once",action="store_true");w.add_argument("--semantic-model",type=Path,help="Optional installed E5 model for automatic local review after ASR")
    s.add_parser("status");c=s.add_parser("cancel");c.add_argument("id")
    a=p.parse_args();q=Queue(a.root)
    if a.cmd=="enqueue":print(q.enqueue(a.source,a.file,a.rights))
    elif a.cmd=="status":print(json.dumps(q.status(),ensure_ascii=False))
    elif a.cmd=="cancel":q.cancel(a.id)
    else:
        if not (a.model/"model.bin").is_file():raise ValueError("local model missing")
        if a.semantic_model:
            from review_cycle import review_tick,validate_model
            validate_model(a.semantic_model)
        while True:
            result=tick(q,a.model,a.threads)
            if a.semantic_model and result in ("done","idle"):
                result=review_tick(q,a.semantic_model,a.threads)
            print(result,flush=True)
            if a.once:return
            time.sleep(2 if result=="done" else 30)
if __name__=="__main__":main()
