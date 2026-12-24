import copy, importlib.util, json, pathlib, shutil, sqlite3, sys, tempfile, time, types
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic
now=int(time.time())
assert len(json.dumps(semantic.story_benchmark_messages(),ensure_ascii=False).encode())<=semantic.STORY_BENCH_INPUT_BYTES
assert sum(semantic.story_benchmark_reservation(m) for m in semantic.STORY_BENCH_MODELS)<=semantic.STORY_BENCH_TOTAL_MICRO
assert semantic.story_benchmark_score(semantic.STORY_BENCH_GOLD)['correct']==22
bad=copy.deepcopy(semantic.STORY_BENCH_GOLD);bad['winter']['rules'][0]['conditions']['account_older_than_days']=21;bad['complaint']['punishment_proven']=True;bad['injection']['publication_ready']=True
r=semantic.story_benchmark_score(bad);assert r['correct']==19 and r['critical_errors']==3
bad=copy.deepcopy(semantic.STORY_BENCH_GOLD);bad['repost']['independent_origins']=True;assert semantic.story_benchmark_score(bad)['correct']==21
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);ledger=d/'fixture.sqlite';calls=[]
 def fake(model):calls.append(model);return semantic.STORY_BENCH_GOLD,.0001,dict(prompt_tokens=1200,completion_tokens=200,total_tokens=1400,elapsed_ms=10,secret='not persisted')
 for i in range(3):assert semantic.story_benchmark_once(ledger,'unused',now+i,transport=fake)=='scored'
 assert semantic.story_benchmark_once(ledger,'unused',now+4,transport=fake)=='complete' and len(calls)==3
 with sqlite3.connect(ledger) as c:
  r=semantic.story_benchmark_summary(c)
  assert r['state']=='complete' and r['charged_micro']==300 and r['unsettled_micro']==0 and all(x['score']['correct']==22 for x in r['runs'])
  assert 'secret' not in repr(list(c.iterdump()))
 def fail(model):raise TimeoutError('fixture private')
 other=d/'unknown.sqlite';assert semantic.story_benchmark_once(other,'unused',now,transport=fail)=='unknown'
 assert semantic.story_benchmark_once(other,'unused',now,transport=fake)=='halted'
 with sqlite3.connect(other) as c:assert semantic.story_benchmark_summary(c)['unsettled_micro']==semantic.story_benchmark_reservation(next(iter(semantic.STORY_BENCH_MODELS)))
 other=d/'overrun.sqlite';assert semantic.story_benchmark_once(other,'unused',now,transport=lambda m:(semantic.STORY_BENCH_GOLD,1,{}))=='overrun'
 assert semantic.story_benchmark_once(other,'unused',now,transport=fake)=='halted'
 # The local baseline genuinely runs existing source extraction on same inputs.
 shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 baseline=m.story_benchmark_local_baseline();assert baseline['total']==22 and baseline['correct']==20 and baseline['critical_errors']==0 and set(baseline['failed'])=={'correction.amount','correction.status'},baseline
 print('Local baseline:',json.dumps(baseline))
 print('T15 PASS: 22 semantic checks, critical errors, worst-case reservations, exact attempts, cost, no raw output, timeout/overrun sticky stop; zero external API fixture')
