import importlib.util,json,pathlib,shutil,sys,tempfile,types
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic
# Holdout separate from model gold: difficult formulations + negation/reporting.
CASES=[
 ('По вашей жалобе принято положительное решение.','accepted'),
 ('Добрый день. В удовлетворении обращения отказано.','rejected'),
 ('Жалобу удовлетворяю частично.','partial'),
 ('Блокировка отменена.','penalty_removed'),
 ('Наказание остается в силе.','penalty_upheld'),
 ('С администратором проведена профилактическая беседа.','staff_action'),
 ('Тема рассмотрена без вынесения решения.','review_only'),
 ('Жалоба возвращена на дооформление.','review_only'),
 ('Наказание не отменено.','no_decision'),
 ('Жалоба одобрена?','no_decision'),
 ('Если жалоба удовлетворена, то будет разбан.','no_decision'),
 ('Не исключаю, что жалоба удовлетворена.','no_decision'),
 ('Ранее жалоба принята.','no_decision'),
 ('Жалоба принята. Жалоба отклонена.','ambiguous'),
 ('Ваша жалоба одобрена частично.','partial'),
 ('Жалоба не принята к рассмотрению.','review_only'),
 ('Слова игрока: «Жалоба принята».','no_decision'),
 ('По жалобе принято отрицательное решение.','rejected'),
 ('Проверка завершена, нарушений не выявлено.','review_only'),
 ('Закрыто.','review_only'),
 ('Любой может написать: отказано.','no_decision'),
 ('Жалоба принята, но после пересмотра отказано.','no_decision'),
 ('Жалоба одобрена. В удовлетворении жалобы отказано.','ambiguous'),
 ('Наказание аннулировано.','penalty_removed'),
 ('Администратор наказан.','staff_action'),
 ('Прошу отменить наказание.','no_decision'),
 ('Нам сообщили, что жалоба одобрена.','no_decision'),
 ('Жалоба одобрена частично, вторую часть отклонили.','partial'),
 ('Жалоба принята. Сейчас решение отменено.','no_decision'),
 ('Жалоба отклонена. После пересмотра решение изменено.','no_decision'),
]
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 mapping={'accept':'accepted','approve':'accepted','deny':'rejected','reject':'rejected','partial':'partial','penalty_removed':'penalty_removed','penalty_correct':'penalty_upheld','staff_action':'staff_action','review_closed':'review_only','procedural_review':'review_only'}
 def classify(t):
  sig={mapping[x] for x in m.forum_reply_parse(t) if x in mapping}
  if 'partial' in sig:return 'partial' if not sig&{'accepted','rejected'} else 'ambiguous'
  sub=sig-{'review_only'}
  return 'ambiguous' if len(sub)>1 else next(iter(sub)) if sub else 'review_only' if 'review_only' in sig else 'no_decision'
 errors=[(t,expected,classify(t)) for t,expected in CASES if classify(t)!=expected]
 print('Holdout',len(CASES)-len(errors),'/',len(CASES),'errors:',json.dumps(errors,ensure_ascii=False))
 if '--score-only' not in sys.argv:
  assert not errors
  for t,expected in CASES:
   label,_=m.forum_reply_representation(t,'<p>'+t+'</p>')
   assert (label in m.FORUM_REPLY_LABELS)==(expected in ('accepted','rejected')),(t,label,expected)
   if expected not in ('accepted','rejected'):
    assert not any(k=='outcome_phrase_mentioned' for k,v in m.forum_statement_literals(t)),(t,m.forum_statement_literals(t))
 print('Model gold local baseline',m.forum_benchmark_local_baseline())
