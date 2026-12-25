import ast,collections,json,pathlib,sqlite3,unittest
from ops import audit_real_editorial_funnel as a
NOW=1798174292
class AuditTest(unittest.TestCase):
 def test_real_code_public_gate_and_counts(self):
  handles,peer_for,classify=a.resolver(pathlib.Path('app.py'),pathlib.Path('radar.py'),NOW)
  c=sqlite3.connect(':memory:')
  c.executescript("""CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));
  CREATE TABLE seen(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id));CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER);
  CREATE TABLE sources(name TEXT PRIMARY KEY,peer INTEGER,success INTEGER);CREATE TABLE catalog(id TEXT,platform TEXT,payload TEXT);
  CREATE TABLE channel_info(peer INTEGER,username TEXT,public_broadcast INTEGER);CREATE TABLE removed_sources(name TEXT);
  CREATE TABLE official_tg_identity(handle TEXT,peer INTEGER,proof TEXT,observed INTEGER);
  CREATE TABLE message_lifecycle(chat INTEGER,id INTEGER,revision INTEGER,edit_ts INTEGER,deleted INTEGER);
  CREATE TABLE radar(chat INTEGER,id INTEGER,score INTEGER,category TEXT,spam INTEGER);
  CREATE TABLE attachments(chat INTEGER,id INTEGER,path TEXT);CREATE TABLE image_ocr(path TEXT,text TEXT);
  CREATE TABLE radar_events(key TEXT, members TEXT);CREATE TABLE editorial_events(event_id TEXT,revision INTEGER);
  CREATE TABLE editorial_tg_pointers(event_id TEXT,event_revision INTEGER,peer INTEGER,message_id INTEGER,message_revision INTEGER);
  """)
  public=-1000000000011;private=-1000000000012
  for handle,p,flag in [('game_public',public,1),('game_private',private,0)]:
   c.execute('INSERT INTO sources VALUES(?,?,?)',(handle,p,NOW))
   c.execute('INSERT INTO channel_info VALUES(?,?,?)',(p,handle,flag))
   c.execute('INSERT INTO catalog VALUES(?,?,?)',('tg:'+handle,'tg',json.dumps(dict(platform='tg',id='tg:'+handle,status='candidate',handle=handle,url='https://t.me/'+handle,ingest_mode='public_posts_only'))))
  for p,i,body,media,rev in [(public,1,'Игрок получил бан на сервере Arizona. Блокировка снята.',0,1),(public,2,'Продам бизнес на сервере.',0,1),(public,3,'Жалоба на игрока: реальное имя секрет.',0,2),(private,4,'Частное сообщение бан игрока',0,1),(public,5,'Дюп',0,1),(public,6,'',1,1)]:
   c.execute('INSERT INTO messages VALUES(?,?,?,?,?)',(p,i,NOW-100,body,media))
   c.execute('INSERT INTO seen VALUES(?,?)',(p,i))
   c.execute('INSERT INTO message_lifecycle VALUES(?,?,?,?,?)',(p,i,rev,0,0))
  c.execute('INSERT INTO seen VALUES(?,?)',(public,10))
  c.executemany('INSERT INTO radar VALUES(?,?,?,?,?)',[(public,1,50,'Сообщество',0),(public,2,20,'Экономика',1),(public,5,45,'Проблемы',0)])
  c.execute('INSERT INTO radar_events VALUES(?,?)',('g',json.dumps([[public,1]])))
  c.execute('INSERT INTO editorial_events VALUES(?,?)',('forum:1',1))
  c.execute('INSERT INTO editorial_tg_pointers VALUES(?,?,?,?,?)',('forum:1',1,public,1,1))
  c.commit();c.execute('PRAGMA query_only=ON')
  before=c.total_changes;s=a.msg_stats(c,NOW);self.assertEqual(s['header_messages'],6);self.assertEqual(s['seen_unique_ids_lifetime'],7);self.assertIsNone(s['repeats_ingest_count'])
  v=a.public_stage(c,NOW,handles,peer_for,classify)
  self.assertEqual(v['eligible_public_sources'],1);self.assertEqual(v['eligible_hot'],5);self.assertEqual(v['windows']['24']['radar_scored'],3);self.assertEqual(v['windows']['24']['short_high_score'],1)
  self.assertEqual(v['radar_member_current_day'],1);self.assertTrue(v['shortlist'][0]['editorial_exact_pointer'])
  dump=json.dumps(v,ensure_ascii=False);self.assertNotIn('Частное',dump);self.assertNotIn('секрет',dump);self.assertEqual(c.total_changes,before)
  c.close()
 def test_ledger_does_not_claim_exact_calls(self):
  c=sqlite3.connect(':memory:')
  c.executescript("""CREATE TABLE reservations(event_id TEXT,revision INTEGER,payload_sha TEXT,model TEXT,stage TEXT,status TEXT,reserved INTEGER,charged INTEGER,created INTEGER);
  CREATE TABLE suggestions(event_id TEXT,revision INTEGER,payload_sha TEXT,stage TEXT,suggestion TEXT,created INTEGER);
  CREATE TABLE flags(name TEXT,value TEXT);""")
  c.executemany('INSERT INTO reservations VALUES(?,?,?,?,?,?,?,?,?)',[('e',1,'a','z-ai/glm','cheap','settled',1050,75,NOW-10),('e',2,'b','z-ai/glm','cheap','settled',1050,10,NOW-3),('f',1,'c','z-ai/glm','cheap','unknown',1050,None,NOW-2)])
  c.execute('INSERT INTO suggestions VALUES(?,?,?,?,?,?)',('e',1,'a','cheap','{}',NOW-8))
  r=a.model_stage(c,NOW);self.assertIsNone(r['provider_calls_exact']);self.assertFalse(r['production_token_usage_retained'])
  self.assertEqual(sum(x['reservations'] for x in r['rolling_24h']),3);self.assertEqual(sum(x['saved_suggestion'] for x in r['rolling_24h']),1)
  c.close()
 def test_external_schema_current_and_distinct(self):
  tree=ast.parse(pathlib.Path('app.py').read_bytes());c=sqlite3.connect(':memory:')
  targets={'external_entries','external_refs','external_sources','counters','forum_details','knowledge_forum_observations','knowledge_forum_facts','editorial_events','editorial_members','editorial_dirty','editorial_relations','editorial_review','knowledge_documents','knowledge_story_candidates','auction_checks'}
  done=set()
  for node in ast.walk(tree):
   if not isinstance(node,ast.Constant) or not isinstance(node.value,str):continue
   import re
   m=re.match(r'CREATE TABLE IF NOT EXISTS (\w+)',node.value)
   if m and m[1] in targets-done:c.execute(node.value);done.add(m[1])
  self.assertEqual(done,targets)
  c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,baseline) VALUES('forum_thread','12','Жалоба в игре','https://forum.arizona-rp.com/threads/12/',?,?,2,0)",(NOW-30,NOW-1))
  c.execute("INSERT INTO external_sources(id,provider,label,url,interval,enabled) VALUES('forum.12','forum_thread','public','https://example.com',60,1)")
  c.execute("INSERT INTO external_refs VALUES('forum.12','forum_thread','12',?)",(NOW,))
  c.execute("INSERT INTO editorial_events VALUES('forum:12','complaint','Жалоба в игре','Drake','reply_available',1,?,?,'fp','[]')",(NOW-30,NOW-1))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status) VALUES('12','forum.12','forum_thread',2,'Жалоба','done',?,?,'30','34','Закрыта')",(NOW,NOW))
  c.execute("INSERT INTO knowledge_forum_observations(provider,thread_id,post_id,source_revision,role,token,shape,text_hash,visible_hash,source_date,observed) VALUES('forum_thread','12','34',2,'reply_statement','tok','both','a','b','2026-12-25',?)",(NOW-1,))
  c.execute("INSERT INTO knowledge_forum_facts VALUES('tok','administrative_statement_mentioned','penalty_removed',0,1,'a',0,1,'b')")
  c.commit();c.execute('pragma query_only=ON')
  x=a.ext_stage(c,NOW);self.assertEqual(x['providers'][0]['first_seen_24h'],1);self.assertEqual(x['providers'][0]['revision_gt1'],1)
  q=a.forum_shortlist(c,NOW);self.assertEqual(q['distinct_candidate_threads'],1);self.assertEqual(q['entries'][0]['typed_statements'][0]['value'],'penalty_removed')
  c.close()
 def test_safe_outline_and_no_raw_fields(self):
  b={'kind':'auction','headline_as_source_label':'Аукцион', 'server_labels_not_verified':'Drake','source_records':[{'url':'https://forum.arizona-rp.com/threads/12/'}], 'local_editorial_outline':{'state':'draft_for_review','facts':[{'attributed_text':'В тексте указан победитель Game_Alias.','source_url':'https://forum.arizona-rp.com/threads/12/post-34','source_date':'2026-12-25','source_token':'secret','section':'result'},{'attributed_text':'паспорт: 123','source_url':'https://forum.arizona-rp.com/threads/12/post-35'}],'missing':['authority_not_verified']},'raw':'PRIVATE'}
  x=a.safe_brief(b);self.assertEqual(len(x['local_outline']['facts']),1);self.assertNotIn('secret',json.dumps(x));self.assertNotIn('PRIVATE',json.dumps(x));self.assertFalse(x['publication_ready'])
  self.assertIsNone(a.url('https://t.me/+invite'));self.assertIsNone(a.sanitize('Мой номер телефона 123'))
  self.assertEqual(a.brief_key('/editorial-brief?id=forum%3A12&revision=2'),('forum:12',2))
  self.assertIsNone(a.brief_key('https://example.com/editorial-brief?id=forum:12&revision=2'))
if __name__=='__main__':unittest.main()
