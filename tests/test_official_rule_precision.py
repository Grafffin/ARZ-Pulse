"""Natural language rule extraction, no speculative condition binding."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 def rules(text):return [json.loads(x[1]) for x in m.knowledge_official_extract(text) if x[0]=='bonus_rule']
 cases=[
 ('Для аккаунтов, зарегистрированных больше 14 дней назад, действует двойной бонус.',[dict(multiplier=2,conditions={'account_older_than_days':14})]),
 ('Пятикратный получают персонажи не ниже 12-го уровня, не входившие минимум 30 дней.',[dict(multiplier=5,conditions={'level_at_least':12,'inactive_days_mentioned':30})]),
 ('Для аккаунтов старше недели x3; x4 без условий.',[dict(multiplier=3,conditions={'account_older_than_days':7})]),
 ('x3 для всех. Аккаунт старше недели получает кейс.',[]),
 ('До x3 для аккаунтов старше недели.',[]),
 ('x3 для аккаунтов старше недели или уровня 10+.',[]),
 ('x3 для аккаунтов старше недели не действует.',[]),
 ('x3 не для аккаунтов старше недели.',[]),
 ('x3 для аккаунтов старше недели?',[]),
 ('x3 и скидка для аккаунтов старше недели.',[]),
 ('x3 для всех, аккаунт старше недели.',[]),
 ('Возможно x3 для аккаунтов старше недели.',[]),
 ('Сказали: x3 для аккаунтов старше недели.',[]),
 ('x3 для аккаунта старше недели или x4 для аккаунта старше 30 дней.',[]),
 ('x3 для аккаунтов старше недели. Аккаунтам старше 20 дней скидка, x4 для игроков 20+ уровня.',[dict(multiplier=3,conditions={'account_older_than_days':7})]), # second phrasing not safely linked
 ]
 for t,w in cases:assert rules(t)==w,(t,rules(t),w)
 def dates(t):return [(x[0],x[1]) for x in m.knowledge_official_extract(t) if x[0] in ('announced_start_date','announced_end_date')]
 assert dates('Зимняя лихорадка стартует 23 декабря 2026. Зимняя лихорадка завершится 31 декабря 2026.')==[('announced_start_date','2026-12-23'),('announced_end_date','2026-12-31')]
 assert dates('Зимняя лихорадка стартует 23 декабря?')==[]
 assert dates('Если акция завершится 31 декабря 2026.')==[]
 assert dates('Акция завершится 31 декабря.')==[('announced_end_date','--12-31')]
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
  for mid,body in ((11,'Зимняя лихорадка стартует 23 декабря 2026.'),(12,'Зимняя лихорадка завершится 22 декабря 2026.')):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,now-200+mid,body));c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,mid))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now);sid=m.knowledge_story_desk(c,now)[0]['story_id']
  packet=m.editorial_story_packet(c,sid,now);assert any(x['kind']=='end_precedes_start' for x in packet['conflicts']) and not packet['model_eligible']
  c.execute("UPDATE messages SET text='Зимняя лихорадка завершится 31 декабря 2026.' WHERE chat=? AND id=12",(peer,));c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=12",(peer,));m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  packet=m.editorial_story_packet(c,sid,now);assert not packet['conflicts'] and packet['model_eligible']
  ref=next(x['ref'] for x in packet['claims'] if x['kind']=='announced_end_date')
  assert m.editorial_packet_plan_validate(packet,dict(angle='event_end',refs=[ref],missing=packet['missing']))
  assert not m.editorial_packet_plan_validate(packet,dict(angle='event_launch',refs=[ref],missing=packet['missing']))
 print('Official rule precision PASS: general paraphrases, alternatives, upper bound, question/negation, separate start/end and contradictory chronology; $0')
