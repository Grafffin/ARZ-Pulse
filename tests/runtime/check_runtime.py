"""Independent synthetic runtime/budget checks. Only disposable copies/SQLite."""
from __future__ import annotations
import argparse,ast,hashlib,importlib.util,json,pathlib,shutil,sqlite3,subprocess,sys,tempfile,datetime,traceback,urllib.request
from unittest.mock import patch
NAMES=set("""vectors announcement_primary_angles announcement_options announcement_model_needed announcement_baseline model_fields required_action build_packet schema validate reserve_cost route verifier micro day canonical global_model_budget_summary global_model_reservation_allowed Ledger NoRedirect OpenRouter ResultStore Worker story_benchmark_messages story_benchmark_score story_benchmark_reservation StoryBenchmarkTransport story_benchmark_once story_benchmark_summary story_shadow_features story_shadow_validate story_shadow_model StoryShadowTransport story_shadow_once story_shadow_summary forum_benchmark_messages forum_benchmark_score forum_benchmark_once forum_benchmark_summary""".split())
ROUTES={'production':'reservations','story_benchmark':'story_benchmark_runs','story_shadow':'story_shadow_runs','forum_benchmark':'forum_benchmark_runs','forum_shadow':'forum_shadow_runs'}
NOW=int(datetime.datetime(2026,12,24,0,0,2,tzinfo=datetime.timezone.utc).timestamp())
def defs(code):return [x.name for x in ast.parse(code).body if isinstance(x,(ast.FunctionDef,ast.ClassDef))]
def build_check(root,tmp):
    dst=tmp/'copy';dst.mkdir()
    shutil.copy2(root/'semantic.py',dst/'semantic.py')
    shutil.copytree(root/'research/model-eval',dst/'research/model-eval',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    original=(dst/'semantic.py').read_bytes()
    names=defs(original)
    assert NAMES<=set(names),(NAMES-set(names))
    assert len(names)==len(set(names)),'duplicate top-level definitions'
    builder=str(dst/'research/model-eval/build_runtime.py')
    subprocess.run([sys.executable,builder,'--check'],cwd=dst,check=True,capture_output=True,timeout=45)
    assert (dst/'semantic.py').read_bytes()==original,'--check modified target'
    alternate=dst/'alternate.py'
    subprocess.run([sys.executable,builder,'--output',str(alternate)],cwd=dst,check=True,capture_output=True,timeout=45)
    assert alternate.read_bytes()==original and (dst/'semantic.py').read_bytes()==original,'--output changed target or differs'
    rounds=[]
    for i in range(2):
        subprocess.run([sys.executable,str(dst/'research/model-eval/build_runtime.py')],cwd=dst,check=True,capture_output=True,timeout=45)
        generated=(dst/'semantic.py').read_bytes()
        new_names=defs(generated)
        assert NAMES<=set(new_names),('missing functions after rebuild',NAMES-set(new_names))
        assert len(new_names)==len(set(new_names)),'rebuilt duplicate definitions'
        rounds.append(generated)
    assert rounds[0]==rounds[1],'not idempotent'
    assert rounds[0]==original,'shipped runtime differs from rebuilt bytes'
    return dst/'semantic.py',dict(definitions=len(names),sha256=hashlib.sha256(original).hexdigest(),rounds=2)
def load(path):
    spec=importlib.util.spec_from_file_location('runtime_under_qa',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def make_db(s,path):
    s.Ledger(path)
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE IF NOT EXISTS story_benchmark_runs(version TEXT,model TEXT,prompt_sha TEXT,reserved INTEGER NOT NULL,status TEXT NOT NULL,charged INTEGER,score TEXT,usage TEXT,started INTEGER,finished INTEGER,PRIMARY KEY(version,model))")
        c.execute("CREATE TABLE IF NOT EXISTS story_shadow_runs(version TEXT,doc TEXT,token TEXT,payload_sha TEXT,model TEXT,reserved INTEGER,status TEXT,charged INTEGER,suggestions TEXT,utc_day TEXT,started INTEGER,finished INTEGER,PRIMARY KEY(version,doc,token,payload_sha))")
        c.execute("CREATE TABLE IF NOT EXISTS forum_benchmark_runs(version TEXT PRIMARY KEY,model TEXT,prompt_sha TEXT,reserved INTEGER,status TEXT,charged INTEGER,score TEXT,usage TEXT,started INTEGER,finished INTEGER)")
        # Dormant future route: only shared ledger accounting, no caller exists.
        c.execute("CREATE TABLE IF NOT EXISTS forum_shadow_runs(started INTEGER,finished INTEGER,reserved INTEGER,status TEXT,charged INTEGER)")
def add(c,route,*,started=NOW,finished=NOW,reserved=1000,charged=1000,status='settled',n='fixture'):
    if route=='production':
        c.execute("INSERT INTO reservations(event_id,revision,payload_sha,model,stage,utc_day,created,reserved,status,charged,finished) VALUES(?,?,?,?,?,?,?,?,?,?,?)",('forum:'+str(100+len(n)),1,n,'fixture','cheap','2026-12-24',started,reserved,status,charged,finished))
    elif route=='story_benchmark':c.execute("INSERT INTO story_benchmark_runs VALUES(?,?,?,?,?,?,NULL,NULL,?,?)",(n,'fixture',n,reserved,status,charged,started,finished))
    elif route=='story_shadow':c.execute("INSERT INTO story_shadow_runs VALUES(?,?,?,?,?,?,?,?,NULL,?,?,?)",(n,'fixture',n,n,'fixture',reserved,status,charged,'2026-12-24',started,finished))
    elif route=='forum_benchmark':c.execute("INSERT INTO forum_benchmark_runs VALUES(?,?,?,?,?,?,NULL,NULL,?,?)",(n,'fixture',n,reserved,status,charged,started,finished))
    else:c.execute("INSERT INTO forum_shadow_runs VALUES(?,?,?,?,?)",(started,finished,reserved,status,charged))
def packet(s,i=900):
    return s.build_packet(local_event_id=f'forum:{i}',revision=1,kind='complaint',reason='no_direct_evidence',verification='needs_review',topics=['правила'],sources=[dict(type='forum_thread',date_precision='exact',same_origin_group=1)])
def worker(s,path,p,transport):
    return s.Worker(s.Ledger(path),s.ResultStore(path),lambda _id:p,transport,clock=lambda:NOW)
def seed_shadow(s,path):
    with sqlite3.connect(path) as c:
        for i,model in enumerate(s.STORY_BENCH_MODELS):
            c.execute("INSERT INTO story_benchmark_runs VALUES(?,?,?,?,?,?,?,?,?,?)",(s.STORY_BENCH_VERSION,model,'seed',100,'scored',100,json.dumps(s.story_benchmark_score(s.STORY_BENCH_GOLD)),'{}',NOW-30,NOW-29))
def shadow_candidate():
    return dict(doc='fixture:bonus',token='revision-1',payload={'lines':[{'ref':'L1','features':{'multiplier_hint':3,'allowed_values':{'account_older_than_days':[7]},'words':['older']}}]})
def no_call(*_args):
    raise AssertionError('unexpected transport called')
def assert_blocks_all(s,path):
    p=packet(s); hits=[]
    def denied(*args):hits.append(args);return None
    assert worker(s,path,p,denied).stage(p,'cheap')==('blocked',None)
    assert s.story_benchmark_once(path,'unused',NOW,transport=denied)=='budget'
    assert s.forum_benchmark_once(path,'unused',NOW,transport=denied)=='budget'
    assert not hits
    seed_shadow(s,path)
    cand=shadow_candidate()
    assert s.story_shadow_once(path,'unused',cand,lambda _doc:cand,NOW,transport=denied)=='budget'
    assert not hits
def tests(s,tmp):
    results={}
    path=tmp/'boundary.sqlite';make_db(s,path)
    with sqlite3.connect(path) as c:
        # UTC midnight must not reset the rolling cap. Inclusive exact 24h
        # boundary; a row older by 1 second drops out only if both dates old.
        add(c,'production',started=NOW-3,finished=NOW-3,charged=250000,n='previous_day')
        add(c,'story_benchmark',started=NOW-86400,finished=NOW-86400,charged=249999,n='exact')
        add(c,'story_shadow',started=NOW-90000,finished=NOW-10,charged=250000,n='finished_late')
        add(c,'forum_benchmark',started=NOW-86401,finished=NOW-86401,charged=888888,n='old')
        add(c,'forum_shadow',started=NOW-4,finished=NOW-4,charged=249999,n='justbefore')
        state=s.global_model_budget_summary(c,NOW)
        assert state['committed_micro']==999998 and state['available_micro']==2 and not state['blocked'],state
        assert set(state['routes'])==set(ROUTES)
        assert s.global_model_reservation_allowed(c,NOW,2) and not s.global_model_reservation_allowed(c,NOW,3)
        assert s.global_model_budget_summary(c,NOW+1)['committed_micro']==749999
    results['rolling_midnight_and_inclusive_boundary']='pass'
    for status,charged in [('pending',None),('unknown',None),('overrun',9000)]:
        path=tmp/f'{status}.sqlite';make_db(s,path)
        with sqlite3.connect(path) as c:
            add(c,'forum_shadow',started=NOW-172800,finished=None,reserved=4000,charged=charged,status=status)
            state=s.global_model_budget_summary(c,NOW)
            assert state['committed_micro']==(9000 if status=='overrun' else 4000) and state['blocked'] and state['routes']['forum_shadow']['unsettled_count']==1
        assert_blocks_all(s,path)
        results[f'old_{status}_blocks_active_routes']='pass'
    path=tmp/'cap.sqlite';make_db(s,path)
    with sqlite3.connect(path) as c:
        # All active routes share cap, even if their local ledger is empty.
        add(c,'forum_shadow',reserved=999999,charged=999999)
    assert_blocks_all(s,path);results['shared_limit_blocks_active_routes']='pass'
    path=tmp/'sticky.sqlite';make_db(s,path);p=packet(s,901);calls=[]
    def overrun(model,payload):calls.append(model);return {},'1.00'
    assert worker(s,path,p,overrun).stage(p,'cheap')[0]=='overrun'
    assert len(calls)==1
    assert worker(s,path,p,overrun).stage(p,'cheap')[0]=='blocked' and len(calls)==1
    with sqlite3.connect(path) as c:
        a=s.global_model_budget_summary(c,NOW+172800);assert a['blocked'] and a['committed_micro']==1000000
    results['actual_fake_overrun_sticky']='pass'
    path=tmp/'uncertain.sqlite';make_db(s,path);p=packet(s,902);calls=[]
    def timeout(model,payload):calls.append(model);raise TimeoutError('synthetic')
    assert worker(s,path,p,timeout).stage(p,'cheap')[0]=='uncertain'
    assert worker(s,path,p,timeout).stage(p,'cheap')[0]=='blocked' and len(calls)==1
    with sqlite3.connect(path) as c:assert s.global_model_budget_summary(c,NOW+10*86400)['blocked']
    results['uncertain_transport_no_retry']='pass'
    path=tmp/'parallel.sqlite';make_db(s,path);p=packet(s,903);calls=[]
    def valid(model,payload):
        calls.append(model)
        # Reentrant different route while production reservation pending.
        assert s.forum_benchmark_once(path,'unused',NOW,transport=no_call)=='budget'
        return dict(priority='normal',action=payload['required_action'],topic='правила',refs=['S1']),'0.000001'
    w=worker(s,path,p,valid)
    assert w.stage(p,'cheap')[0]=='saved';assert w.stage(p,'cheap')[0]=='cached' and len(calls)==1
    assert s.forum_benchmark_once(path,'unused',NOW,transport=lambda *a:({k:v for k,_,v in s.FORUM_BENCH_CASES},'0.000001',{}))=='scored'
    with sqlite3.connect(path) as c:
        a=s.global_model_budget_summary(c,NOW);assert a['committed_micro']==2 and not a['blocked'],a
    results['pending_serializes_routes_then_releases_after_settlement']='pass'
    path=tmp/'verification.sqlite';make_db(s,path);p=packet(s,904);calls=[]
    def valid_high(model,payload):
        calls.append(model)
        return dict(priority='high',action=payload['required_action'],topic='правила',refs=['S1']),'0.000001'
    w=worker(s,path,p,valid_high)
    status,cheap=w.stage(p,'cheap');assert status=='saved'
    with sqlite3.connect(path) as c:add(c,'forum_shadow',status='pending',reserved=100,charged=None,finished=None)
    assert w.stage(p,'verify',cheap)[0]=='blocked' and len(calls)==1
    with sqlite3.connect(path) as c:c.execute("UPDATE forum_shadow_runs SET status='settled',charged=0,finished=?",(NOW,))
    assert w.stage(p,'verify',cheap)[0]=='saved' and len(calls)==2
    results['verify_stage_shares_global_budget']='pass'
    return results
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--budget-only',action='store_true',help='run shipped runtime despite builder mismatch; never considered full build pass');a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='arz-runtime-qa-') as d:
        tmp=pathlib.Path(d);build=None;error=None
        if not a.budget_only:
            try:path,build=build_check(a.root.resolve(),tmp)
            except (AssertionError,subprocess.SubprocessError) as e:error=str(e);path=a.root/'semantic.py'
        else:path=a.root/'semantic.py'
        # Explicit global provider guard in addition to all injected fake calls.
        with patch.object(urllib.request,'build_opener',side_effect=AssertionError('network forbidden')),patch.object(urllib.request,'urlopen',side_effect=AssertionError('network forbidden')):
            module=load(path)
            with patch.object(module.time,'time',return_value=NOW):
                out=tests(module,tmp)
        print(json.dumps(dict(build=build,build_error=error,budget_only=a.budget_only,budget=out,network_calls=0,real_cost_usd=0,scope='synthetic SQL and transport only'),indent=2))
        return bool(error)
if __name__=='__main__':raise SystemExit(main())
