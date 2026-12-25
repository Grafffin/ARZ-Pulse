import pathlib,sqlite3,unittest
from ops.replay_retained_forum_v8 import functions,replay
NOW=1798174292
class Replay(unittest.TestCase):
 def test_real_module_and_retained_metadata(self):
  c=sqlite3.connect(':memory:');classify,closed=functions(pathlib.Path('app.py'))
  c.executescript("""CREATE TABLE knowledge_forum_observations(id INTEGER,provider TEXT,thread_id TEXT,post_id TEXT,source_revision INTEGER,role TEXT,token TEXT,shape TEXT,text_hash TEXT,visible_hash TEXT,observed INTEGER);
  CREATE TABLE external_entries(provider TEXT,remote_id TEXT,revision INTEGER,flags TEXT);
  CREATE TABLE external_refs(source_id TEXT,provider TEXT,remote_id TEXT);
  CREATE TABLE external_sources(id TEXT,enabled INTEGER);
  CREATE TABLE forum_case_reply_observation(token TEXT,crosscheck TEXT,comparison TEXT);
  CREATE TABLE forum_details(provider TEXT,thread_id TEXT,revision INTEGER,phase TEXT,post_id TEXT);
  CREATE TABLE knowledge_forum_facts(token TEXT,kind TEXT,value TEXT);""")
  c.executemany('INSERT INTO external_sources VALUES(?,?)',[('forum.3630',1),('forum.1207',1),('forum.1294',0)])
  for i,sid,age,flag,rev,kind,value in [
   (1,'forum.3630',20,'Закрыта',1,'administrative_statement_mentioned','review_closed'),
   (2,'forum.3630',40,'Закрыта',1,'outcome_phrase_mentioned','accepted_mentioned'),
   (3,'forum.1207',50,'Закрыта',1,'administrative_statement_mentioned','penalty_correct'),
   (4,'forum.3630',90000,'Закрыта',1,'administrative_statement_mentioned','review_closed'),
   (5,'forum.3630',30,'Открыта',1,'administrative_statement_mentioned','review_closed'),
   (6,'forum.1294',10,'Закрыта',1,'administrative_statement_mentioned','review_closed')]:
   t=str(i);p='forum_thread'
   c.execute('INSERT INTO external_entries VALUES(?,?,?,?)',(p,t,rev,'Drake · Жалоба: заявление, не доказанный факт · '+flag))
   c.execute('INSERT INTO external_refs VALUES(?,?,?)',(sid,p,t))
   c.execute('INSERT INTO knowledge_forum_observations VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i,p,t,'11',rev,'reply_statement',t,'both','a'*64,'b'*64,NOW-age))
   c.execute('INSERT INTO forum_case_reply_observation VALUES(?,?,?)',(t,'same','same_label' if i==2 else 'no_recognized_signal'))
   c.execute('INSERT INTO forum_details VALUES(?,?,?,?,?)',(p,t,rev,'done','11'))
   c.execute('INSERT INTO knowledge_forum_facts VALUES(?,?,?)',(t,kind,value))
  c.commit();c.execute('pragma query_only=ON');before=c.total_changes;r=replay(c,NOW,classify,closed)
  self.assertEqual(r['scanned'],4);self.assertEqual(r['counts']['closed_reply_observed'],3);self.assertEqual(r['counts']['pilot_scope_closed_reply'],2)
  self.assertEqual(r['legacy_band_replayed_pilot_scope'],{'formal_closure_only':1,'explicit_disposition_statement':1})
  self.assertEqual(r['v8_paired_reparsed'],0);self.assertEqual(r['pilot_scope_two_hashes'],2);self.assertEqual(r['v8_reason'],'raw_visible_bodies_not_retained')
  self.assertEqual(c.total_changes,before);self.assertFalse(r['publication_ready'])
if __name__=='__main__':unittest.main()
