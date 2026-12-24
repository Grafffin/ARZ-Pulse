"""P39 paired actual local DB on a deliberately labeled holdout.
Legacy code path runs on a disposable DB, with embeddings explicitly stubbed
empty. Candidate is a read-only pointer admission path, NOT a clustering model.
No provider, live content, model call, source changes or production metrics.
"""
import json,runpy,tempfile,time,types,statistics,itertools,collections
from unittest.mock import patch
import radar
from editorial_ui.radar_intake import read_radar_intake
B=runpy.run_path("tests/performance/bench_history.py")
S=runpy.run_path("tests/test_workspace_radar_intake.py")
N=B["NOW"];P1=-1002222222221;P2=-1002222222222;P3=-1002222222223;P4=-1002222222224
NAMES={P1:"fixture_alpha",P2:"fixture_beta",P3:"fixture_gamma",P4:"fixture_excluded"}
# truth means a useful source pointer to review, not an actual news verdict.
# Distinct synthetic episodes are explicitly assigned BEFORE any detector.
CASES=[
 (P1,1,"Бан",True,"short_ban","short_watch","ban_alpha",1,0,10),
 (P1,2,"Сбой",True,"short_outage","short_watch","outage_alpha",1,0,12),
 (P2,3,"Аукцион",True,"short_auction","short_watch","auction_beta",1,0,13),
 (P2,4,"Промокод",True,"short_promo","short_watch","promo_beta",1,0,15),
 (P1,5,"Обновление на игровом сервере: добавили новую механику для всех участников события.",True,"long_update","topic_watch","patch_alpha",1,0,36),
 (P1,6,"Сбой на сервере Drake: недоступна часть функций игрового мира, идёт проверка.",True,"named_server_a","topic_watch","outage_alpha",1,0,40),
 (P2,7,"Сбой на сервере Mesa: недоступна часть функций игрового мира, идёт проверка.",True,"named_server_b","topic_watch","outage_beta",1,0,41),
 # Identical public text can describe two unrelated events. Unknown scope.
 (P1,8,"Сервер не работает, наблюдается новый сбой после обновления клиента.",True,"copy_text_a","topic_watch","outage_alpha",1,0,80),
 (P2,9,"Сервер не работает, наблюдается новый сбой после обновления клиента.",True,"copy_text_b","topic_watch","outage_beta",1,0,81),
 (P3,10,"https://forum.arizona-rp.com/threads/9000/post-910009",True,"exact_known_post","explicit_reference","forum_case",1,0,90),
 (P3,11,"https://forum.arizona-rp.com/threads/999999999/",True,"unknown_thread_pointer","explicit_reference","unknown_forum_case",1,0,92),
 (P2,12,"Рынок предметов: цены на несколько ресурсов сильно изменились за последние сутки.",True,"market_report","topic_watch","market_beta",1,0,99),
 (P3,13,"Бан? Это шутка, кто знает?",True,"uncertain_question","question_or_uncertain","unknown_question",1,0,107),
 (P1,14,"Куплю новый автомобиль после обновления, предложения в игре.",False,"routine_ad_update",None,None,1,0,110),
 (P2,15,"Продам редкий груз, цена обсуждается на рынке.",False,"routine_trade",None,None,1,0,112),
 (P3,16,"Всем добрый вечер, обычное сообщение без игровой новости.",False,"routine_chat",None,None,1,0,115),
 (P1,17,"Бан администратора: обсуждается жалоба на сервере и причины решения.",False,"deleted",None,None,1,1,120),
 (P1,18,"Обновление, сервер не работает, жалоба и новый игровой конфликт.",False,"unversioned",None,None,None,0,130),
 (P1,19,"Сбой после обновления клиента, обсуждается проблема производительности. "+"x"*16001,False,"truncated",None,None,1,0,140),
 (P4,20,"Сбой на игровом сервере: новый патч и проблема входа.",False,"excluded_source",None,None,1,0,145),
 (P3,21,"Новое обновление, изменения игрового рынка и аукциона, проверка правил.",True,"current_edit","topic_watch","patch_gamma",2,0,150),
 (P1,22,"Промокод за объявленное событие, игровой сервер ожидал новый выпуск.",False,"outside_15m",None,None,1,0,1200),
 (P2,23,"https://forum.arizona-rp.com.evil.invalid/threads/9000/",False,"lookalike_url",None,None,1,0,160),
]
def prepare(m,rows=CASES):
 B["setup"](m,1,10)
 with m.db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS image_ocr(path TEXT PRIMARY KEY,text TEXT NOT NULL,status TEXT NOT NULL,updated INTEGER NOT NULL)")
  for peer,name in NAMES.items():S["source"](m,c,name,peer,N,"excluded" if peer==P4 else "active_verified")
  for peer,mid,body,truth,label,attention,episode,rev,deleted,age in rows:
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,N-age,body))
   if rev is not None:c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted,edit_ts) VALUES(?,?,?,?,?)",(peer,mid,rev,deleted,N-5 if rev>1 else 0))
def compare(m,rows=CASES):
 cases={(x[0],x[1]):x for x in rows};expected={k for k,x in cases.items() if x[3]};eligible_keys={k for k,x in cases.items() if x[-1]<900}
 urls={f"https://t.me/{NAMES[k[0]]}/{k[1]}":k for k in cases}
 old_times=[];new_times=[]
 def legacy():
  # Reset only the disposable fixture's cached rows between cold repetitions.
  with m.db() as c:
   if c.execute("SELECT 1 FROM sqlite_master WHERE name='radar'").fetchone():c.execute("DELETE FROM radar")
  t=time.perf_counter()
  with patch.object(radar,"time",B["TimeProxy"]()),patch.object(radar,"semantic",types.SimpleNamespace(vectors=lambda *args,**kw:{})):
   radar.run(m.db,eligible=m.editorial_public_tg_peers,server_names=("Drake","Mesa"))
  old_times.append((time.perf_counter()-t)*1000)
  with m.db() as c:return [set(tuple(x) for x in json.loads(v)) for v, in c.execute("SELECT members FROM radar_events")]
 def candidate():
  t=time.perf_counter()
  with m.db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN");v=read_radar_intake(m,c,N)
  new_times.append((time.perf_counter()-t)*1000);return v
 old=legacy();new=candidate()
 for _ in range(4):legacy();candidate()
 old_keys={k for g in old for k in g}&eligible_keys
 by={urls[x["url"]]:x for x in new["rows"]};new_keys=set(by)
 def metrics(found):
  return dict(eligible_pointer_truth=len(expected),admitted=len(found),true=len(found&expected),missed=[cases[k][4] for k in sorted(expected-found)],non_news_admitted=[cases[k][4] for k in sorted(found-expected)])
 pairs={tuple(sorted(q)) for g in old for q in itertools.combinations(sorted(g&expected),2)}
 true_pairs={tuple(sorted(q)) for q in itertools.combinations(sorted(expected),2) if cases[q[0]][6]==cases[q[1]][6]}
 false_pairs=pairs-true_pairs
 # New intake does not cluster: no claim of improved clustering accuracy.
 # Attention labels are evaluated only for admitted hand-labeled pointers.
 mismatches=[cases[k][4] for k in sorted(expected&new_keys) if by[k].get("attention")!=cases[k][5]]
 return dict(mode="synthetic_local_actual_db",fixture_rows=len(rows),same_window_seconds=900,legacy_lexical_no_embeddings=metrics(old_keys),read_only_candidate=metrics(new_keys),legacy_group_hypotheses=dict(known_truth_pairs=len(true_pairs),returned_pairs=len(pairs),false_pairs=len(false_pairs),missed_same_episode_pairs=len(true_pairs-pairs)),
  candidate_grouping="not_attempted_no_merges",attention_mismatch=mismatches,exact_known_case_pointers=sum(q["relationship"]=="same_known_post" for row in new["rows"] for q in row["citations"]),legacy_stale_groups=new["legacy_stale_groups"],sample_copy_count=new["copy_count_sample"],timing=dict(legacy_cold_write_median_ms=round(statistics.median(old_times),3),candidate_read_median_ms=round(statistics.median(new_times),3),not_equivalent_workloads=True),publication_ready=False,proof_count=None)
def run(rows=CASES):
 with tempfile.TemporaryDirectory() as root:
  m=B["fixture_app"](root)
  try:prepare(m,rows);return compare(m,rows)
  finally:m.c.close()
if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
