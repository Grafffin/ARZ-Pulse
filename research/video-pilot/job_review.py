"""Review one locally processed authorized video job. No network by default.
Export a selected local clip or explicitly send minimal timecodes to ARZ Pulse.
The queue's verified source ID and SHA are used instead of manually retyping IDs."""
import argparse,getpass,json,math,os,re,sqlite3,sys
from pathlib import Path
import video_radar
import upload_review

def load_job(root,job_id,verify_source=False):
    if not isinstance(job_id,str) or not re.fullmatch('[a-f0-9]{32}',job_id):
        raise ValueError('invalid job ID')
    root=Path(root).resolve(strict=True)
    db=root/'jobs.sqlite'
    if db.is_symlink() or not db.is_file():raise ValueError('queue missing')
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        row=c.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
    if not row or row['state']!='done':raise ValueError('job is not completed')
    if row['rights'] not in ('owner','permission') or not re.fullmatch('[a-f0-9]{64}',row['hash']):
        raise ValueError('job authorization or hash missing')
    result=Path(row['result'])
    target=root/'results'/(job_id+'-'+str(row['attempts']))/'panel-review.json'
    if target.parent.is_symlink() or (root/'results').is_symlink() or result.is_symlink() or result.resolve(strict=True)!=target.resolve(strict=True) or not target.resolve().is_relative_to(root):
        raise ValueError('unsafe result location')
    if result.stat().st_size>64000:raise ValueError('manifest too large')
    v=json.loads(result.read_text(encoding='utf-8'))
    if not isinstance(v,dict) or set(v)!={'version','rights','input_sha256','duration','candidates'} or v['version']!='0.1' or v['rights']!=row['rights'] or v['input_sha256']!=row['hash']:
        raise ValueError('invalid minimal manifest or mismatch')
    dur=v['duration']
    if type(dur) not in (int,float) or not math.isfinite(dur) or not 0<dur<=3600:raise ValueError('invalid duration')
    if not isinstance(v['candidates'],list) or len(v['candidates'])>100:raise ValueError('invalid candidates')
    ids=set()
    for hit in v['candidates']:
        if not isinstance(hit,dict) or set(hit)!={'id','start','end','topics','low_confidence'} or type(hit['id']) is not int or hit['id']<=0 or hit['id'] in ids:
            raise ValueError('invalid candidate identity')
        ids.add(hit['id'])
        start,end=hit['start'],hit['end']
        if type(start) not in (int,float) or type(end) not in (int,float) or not math.isfinite(start) or not math.isfinite(end) or not 0<=start<end<=dur+.001 or end-start>90:
            raise ValueError('invalid timecodes')
        if not isinstance(hit['topics'],list) or not 1<=len(hit['topics'])<=8 or any(not isinstance(t,str) or t not in video_radar.TOPICS for t in hit['topics']) or type(hit['low_confidence']) is not bool:
            raise ValueError('unexpected topics or confidence')
    source=Path(row['path'])
    if verify_source:
        if not source.is_file() or source.stat().st_size>2*1024**3 or video_radar.sha(source)!=row['hash']:
            raise ValueError('source changed or missing')
    return dict(row),result,v

def transfer(root,job_id,origin,revision,token,confirmed,send=upload_review.upload):
    if not confirmed:raise ValueError('explicit rights confirmation required')
    if type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('invalid revision')
    job,result,manifest=load_job(root,job_id,verify_source=True)
    source=job['source']
    m=re.fullmatch(r'(youtube):([A-Za-z0-9_-]{11})|(rutube):([a-f0-9]{32})',source)
    if not m:raise ValueError('bind the authorized file to an exact video ID before processing; local-only job cannot be uploaded')
    provider,remote=(m[1],m[2]) if m[1] else (m[3],m[4])
    return send(origin,token,provider,remote,revision,manifest)

def export_clip(root,job_id,candidate,output,confirmed,clip=video_radar.clip):
    if not confirmed:raise ValueError('explicit rights confirmation required')
    job,result,manifest=load_job(root,job_id,verify_source=True)
    out=Path(output).absolute()
    if not out.parent.is_dir() or out.exists():raise ValueError('output must be a new file in an existing folder')
    if type(candidate) is not int or candidate not in {x['id'] for x in manifest['candidates']}:raise ValueError('unknown candidate')
    return clip(Path(job['path']),result,candidate,out)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True)
    sub=p.add_subparsers(dest='command',required=True)
    v=sub.add_parser('preview');v.add_argument('job')
    c=sub.add_parser('clip');c.add_argument('job');c.add_argument('candidate',type=int);c.add_argument('output',type=Path);c.add_argument('--confirm-rights',action='store_true')
    u=sub.add_parser('upload');u.add_argument('job');u.add_argument('--url',required=True);u.add_argument('--revision',required=True,type=int);u.add_argument('--confirm-rights',action='store_true')
    a=p.parse_args()
    try:
        if a.command=='preview':
            row,_,v=load_job(a.root,a.job)
            print(json.dumps(dict(source=row['source'],rights=row['rights'],source_hash_rechecked=False,duration=v['duration'],candidates=v['candidates']),ensure_ascii=False,indent=2))
        elif a.command=='clip':print(json.dumps(export_clip(a.root,a.job,a.candidate,a.output,a.confirm_rights),ensure_ascii=False))
        else:
            if not a.confirm_rights:p.error('--confirm-rights is required')
            token=getpass.getpass('Worker token: ').strip()
            print(transfer(a.root,a.job,a.url,a.revision,token,True))
    except (ValueError,OSError,RuntimeError,sqlite3.Error) as e:
        print('Job action failed:',str(e) if isinstance(e,(ValueError,RuntimeError)) else 'Local file/database error',file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
