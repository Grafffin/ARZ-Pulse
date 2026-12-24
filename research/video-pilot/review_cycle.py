"""Passive local review for authorized completed ASR jobs. No upload or fetch."""
import argparse, json, os, re, shutil, sqlite3, subprocess, sys, time
from pathlib import Path
import psutil
import local_queue as w
from job_review import load_job
from combined_review import load_bundle

REVIEW_LEASE=1800

def validate_model(model):
    p=Path(model).resolve(strict=True)
    if not p.is_dir() or any(not (p/n).is_file() or (p/n).is_symlink() for n in ('model.onnx','tokenizer.json')):
        raise ValueError('local E5 model and tokenizer required')
    return p

def claim(queue,now):
    with queue.db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute("UPDATE combined_jobs SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'retry' END,lease=0,error='expired_lease',due=? WHERE state='running' AND lease<=?",(w.MAX_ATTEMPTS,now,now))
        if c.execute("SELECT 1 FROM jobs WHERE state IN ('running','cancelling')").fetchone() or c.execute("SELECT 1 FROM combined_jobs WHERE state='running'").fetchone():return None
        row=c.execute("""SELECT j.id,coalesce(r.attempts,0) attempts FROM jobs j LEFT JOIN combined_jobs r ON r.job=j.id
            WHERE j.state='done' AND j.rights IN ('owner','permission') AND (r.job IS NULL OR (r.state='retry' AND r.due<=?)) ORDER BY j.rowid LIMIT 1""",(now,)).fetchone()
        if not row:return None
        job,attempt=row['id'],row['attempts']+1
        c.execute("""INSERT INTO combined_jobs(job,state,attempts,lease) VALUES(?,'running',?,?)
              ON CONFLICT(job) DO UPDATE SET state='running',attempts=excluded.attempts,lease=excluded.lease,error=''""",(job,attempt,now+REVIEW_LEASE))
        return job,attempt

def finish(queue,job,attempt,error,result='',peak=0,pause=False):
    state='done' if not error else 'retry' if pause or attempt<w.MAX_ATTEMPTS else 'failed'
    with queue.db() as c:
        return c.execute("UPDATE combined_jobs SET state=?,attempts=?,due=?,lease=0,result=?,error=?,peak_rss=? WHERE job=? AND state='running' AND attempts=?",
                         (state,attempt-int(pause),int(time.time())+min(300,30*2**attempt),result,error,peak,job,attempt)).rowcount==1

def review_tick(queue,model,threads=2,runner=subprocess.Popen):
    if not queue.resource_ok():return 'review_resources_paused'
    model=validate_model(model)
    item=claim(queue,int(time.time()))
    if not item:return 'review_idle'
    job,attempt=item;peak=0;proc=None;out=None;err='';pause=False
    try:
        row,manifest,_=load_job(queue.root,job,verify_source=True)
        # Attempt-specific private path; never replace a manual review or a previous attempt.
        out=manifest.parent/('auto-combined-'+str(attempt)+'.json')
        if out.exists() or out.is_symlink():raise ValueError('output already exists')
        cmd=[sys.executable,str(Path(__file__).with_name('combined_review.py')),'--root',str(queue.root),'--job',job,'build',str(out),'--model',str(model),'--threads',str(max(1,min(threads,4)))]
        env={**os.environ,'HF_HUB_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1','OMP_NUM_THREADS':'1'}
        proc=runner(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
        try:
            child=psutil.Process(proc.pid);child.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else max(10,child.nice()))
        except (psutil.Error,OSError):pass
        deadline=time.monotonic()+REVIEW_LEASE-30
        while proc.poll() is None:
            peak=max(peak,w.tree_rss(proc.pid))
            if peak>w.MAX_RSS:err='rss_limit';break
            if psutil.virtual_memory().available<768*w.MIB or shutil.disk_usage(queue.root).free<w.MIN_FREE:err='resource_pressure';pause=True;break
            if time.monotonic()>deadline:err='timeout';break
            time.sleep(.5)
        if err:w.kill_tree(proc)
        elif proc.returncode!=0:err='worker_failed'
        else:load_bundle(queue.root,job,out) # validates hash, rights, spans and status
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,psutil.Error,subprocess.SubprocessError):
        if proc and proc.poll() is None:w.kill_tree(proc)
        err='validation_failed'
    # A pause consumes no attempt; discard only our own private failed output.
    if err and out is not None and proc is not None and out.is_file() and not out.is_symlink():
        out.unlink()
    recorded=finish(queue,job,attempt,err,str(out) if not err else '',peak,pause)
    return ('review_'+err if err else 'review_done') if recorded else 'review_stale_lease'

def summary(queue):
    with queue.db() as c:
        counts=dict(c.execute('SELECT state,count(*) FROM combined_jobs GROUP BY state'))
        awaiting=c.execute("SELECT count(*) FROM jobs j LEFT JOIN combined_jobs r ON r.job=j.id WHERE j.state='done' AND j.rights IN ('owner','permission') AND r.job IS NULL").fetchone()[0]
    return {'awaiting_review':awaiting,'review_states':counts,'upload_enabled':False,'publication_ready':False}

def ready(queue):
    with queue.db() as c:
        rows=c.execute("SELECT job,result FROM combined_jobs WHERE state='done' ORDER BY rowid DESC LIMIT 100").fetchall()
    items=[]
    for row in rows:
        try:
            path=Path(row['result']);base=queue.results.resolve()
            if path.is_symlink() or not path.resolve(strict=True).is_relative_to(base) or not re.fullmatch(r'auto-combined-[1-9][0-9]*\.json',path.name):continue
            _,bundle=load_bundle(queue.root,row['job'],path)
            items.append({'job':row['job'],'bundle':str(path.relative_to(queue.root)),'candidates':len(bundle['candidates'])})
        except (ValueError,OSError,sqlite3.Error):continue
    return {'ready_for_human_review':items,'upload_enabled':False,'publication_ready':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--model',type=Path);p.add_argument('--threads',type=int,default=2);flags=p.add_mutually_exclusive_group();flags.add_argument('--status',action='store_true');flags.add_argument('--ready',action='store_true');p.add_argument('--once',action='store_true');a=p.parse_args()
    q=w.Queue(a.root)
    if a.status:print(json.dumps(summary(q)));return
    if a.ready:print(json.dumps(ready(q)));return
    if not a.model:p.error('--model required')
    validate_model(a.model)
    while True:
        out=review_tick(q,a.model,a.threads);print(out,flush=True)
        if a.once:return
        time.sleep(2 if out=='review_done' else 30)
if __name__=='__main__':main()
