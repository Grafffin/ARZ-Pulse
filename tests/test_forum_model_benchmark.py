import importlib.util,json,pathlib,shutil,sqlite3,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic as s
now=int(time.time())
gold={k:v for k,_,v in s.FORUM_BENCH_CASES}
assert s.forum_benchmark_score(gold)['correct']==18
bad=dict(gold,k='accepted',o='rejected');assert s.forum_benchmark_score(bad)['critical_errors']==2
assert not s.forum_benchmark_score(dict(gold,extra='accepted'))['schema_ok']
assert len(json.dumps(s.forum_benchmark_messages(),ensure_ascii=False).encode())<=s.FORUM_BENCH_INPUT_BOUND
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);ledger=d/'test.sqlite';calls=[]
 def fake(model,messages):
  calls.append(model);assert messages==s.forum_benchmark_messages();return gold,.0001,dict(prompt_tokens=100,completion_tokens=80,secret='do not persist')
 assert s.forum_benchmark_once(ledger,'unused',now,transport=fake)=='scored'
 assert s.forum_benchmark_once(ledger,'unused',now+1,transport=fake)=='already_checked' and len(calls)==1
 with sqlite3.connect(ledger) as c:
  r=s.forum_benchmark_summary(c);assert r['score']['correct']==18 and r['charged_micro']==100 and 'secret' not in repr(r)
  assert s.global_model_budget_summary(c,now)['committed_micro']==100
 shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 baseline=m.forum_benchmark_local_baseline();assert baseline['correct']<18 and baseline['total']==18,baseline
 print('Forum baseline:',json.dumps(baseline))
print('Forum model gold PASS: 18 synthetic decision cases, exact schema, critical errors, one bounded attempt, aggregate cost and no raw answer; $0 fixture')
