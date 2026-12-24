import importlib.util,json,pathlib,shutil,sqlite3,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic
now=int(time.time())
assert semantic.story_shadow_features('x3 или x4 для аккаунтов старше недели') is None
assert semantic.story_shadow_features('Не действует тройной бонус для аккаунтов старше недели') is None
assert semantic.story_shadow_features('x3 для аккаунтов старше недели @hidden') is None
assert semantic.story_shadow_features('до x3 для аккаунтов старше недели') is None
assert semantic.story_shadow_features('x3 для аккаунтов старше недели?') is None
assert semantic.story_shadow_features('x3 не для аккаунтов старше недели') is None
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE;e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 resolved='Для аккаунтов, зарегистрированных более недели назад, действует тройной бонус. Четырёхкратный получают персонажи не ниже десятого уровня, не входившие минимум 21 день.'
 body='Синтетическое ФИО не передаётся. Для аккаунтов старше недели бонус в три раза. В четыре раза получают персонажи не ниже десятого уровня, не входившие минимум 21 день.'
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,e,now)
  for mid,txt,rev in ((1,body,1),(2,'x3 — для аккаунтов старше недели.',1),(3,body,None),(4,resolved,1)):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,now-10,txt))
   if rev:c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,?)",(peer,mid,rev))
 doc=f'official_tg:{-peer}:1';cand=m.story_shadow_current(doc,now)
 assert cand and len(cand['payload']['lines'])==2 and 'ФИО' not in repr(cand['payload']) and str(peer) not in repr(cand['payload']) and 'тройной' not in repr(cand['payload'])
 assert m.story_shadow_current(f'official_tg:{-peer}:2',now) is None
 assert m.story_shadow_current(f'official_tg:{-peer}:3',now) is None
 assert m.story_shadow_current(f'official_tg:{-peer}:4',now) is None # new local grammar avoids paid pass
 rules=dict(rules=[dict(ref='L1',multiplier=3,conditions={'account_older_than_days':7}),dict(ref='L2',multiplier=4,conditions={'level_at_least':10,'inactive_days_mentioned':21})])
 assert len(semantic.story_shadow_validate(cand['payload'],rules))==2
 for bad in [dict(rules=[dict(ref='L2',multiplier=4,conditions={'level_at_least':21,'inactive_days_mentioned':10})]),dict(rules=[dict(ref='L2',multiplier=4,conditions={'level_at_least':10})]),dict(rules=[dict(ref='L1',multiplier=9,conditions={'account_older_than_days':7})])]:
  try:semantic.story_shadow_validate(cand['payload'],bad);assert False
  except ValueError:pass
 assert m._model_db_valid(create=True);ledger=m.DATA/m.MODEL_DB_NAME
 for i in range(3):assert semantic.story_benchmark_once(ledger,'unused',now+i,transport=lambda model:(semantic.STORY_BENCH_GOLD,.0001,{}))=='scored'
 assert m.story_shadow_candidate(now)==cand
 seen=[]
 def fake(model,payload):seen.append(payload);assert set(payload)=={'lines'};return rules,.0001
 assert semantic.story_shadow_once(ledger,'unused',cand,lambda d:m.story_shadow_current(d,now),now,transport=fake)=='proposal'
 assert len(seen)==1 and len(m.story_shadow_suggestions(doc,now))==2
 assert m.story_shadow_candidate(now) is None
 assert semantic.story_shadow_once(ledger,'unused',cand,lambda d:m.story_shadow_current(d,now),now,transport=fake)=='already_checked'
 with sqlite3.connect(ledger) as c:assert semantic.story_shadow_summary(c)['charged_micro']==100
 with m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=1",(peer,))
 assert m.story_shadow_suggestions(doc,now)==[]
 print('T15 passive shadow PASS: no raw source/identity, local ambiguity and complete per-condition value guard, exact current revision, one call, budget ledger, no auto fact; $0 fixture')
