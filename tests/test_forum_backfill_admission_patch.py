"""Reproduces measured 497 due / 2691 eligible unqueued on local SQLite.
Tests queue admission, not real editorial quality; never imports app or requests HTTP.
"""
import ast,datetime,hashlib,pathlib,re,sqlite3,subprocess,tempfile,unittest
NOW=1798174292
BASE='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
FUNCS={'editorial_source_stamp','forum_listing_closed','forum_detail_date_band','forum_detail_exact_band','forum_detail_priority','forum_detail_select_policy','forum_recent_detail_candidates','external_forum_detail_backfill','forum_detail_select_for_tick'}
def parsed(source):
 tree=ast.parse(source)
 body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in FUNCS or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('FORUM_DETAIL_WHEEL','FORUM_DETAIL_LANES') for t in n.targets)]
 scope={'datetime':datetime,'re':re,'EXT_FORUM_CONFIG':{'forum.3630':{'kind':'complaint'}},'EXTERNAL_SPECS':{'forum.3630':('forum_thread',)},'forum_cached_review':lambda c,now:None}
 exec(compile(ast.Module(body=body,type_ignores=[]),'audited_subset','exec'),scope);return scope
def fixture(due,missing,continuation=False):
 c=sqlite3.connect(':memory:')
 c.executescript("""CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER);
 CREATE TABLE external_sources(id TEXT PRIMARY KEY,provider TEXT,enabled INTEGER);
 CREATE TABLE external_entries(provider TEXT,remote_id TEXT,title TEXT,revision INTEGER,published_label TEXT,url TEXT,flags TEXT,PRIMARY KEY(provider,remote_id));
 CREATE TABLE external_refs(source_id TEXT,provider TEXT,remote_id TEXT);
 CREATE TABLE forum_listing_versions(provider TEXT,thread_id TEXT,source_token INTEGER,pending_since INTEGER);
 CREATE TABLE forum_details(thread_id TEXT PRIMARY KEY,source_id TEXT,provider TEXT,revision INTEGER,phase TEXT,pages INTEGER DEFAULT 0,original_id TEXT DEFAULT '',post_id TEXT DEFAULT '',failures INTEGER DEFAULT 0,status TEXT DEFAULT '',due INTEGER,updated INTEGER,title TEXT,reply_date TEXT DEFAULT '',reply_url TEXT DEFAULT '',reply_label TEXT DEFAULT '');
 """)
 c.execute("INSERT INTO external_sources VALUES('forum.3630','forum_thread',1)")
 for i in range(1,due+missing+1):
  tid=str(1000+i);sec=NOW-3600 if i<=due else NOW-60-i%60
  pub=datetime.datetime.fromtimestamp(sec,datetime.timezone.utc).isoformat()
  c.execute('INSERT INTO external_entries VALUES(?,?,?,?,?,?,?)',('forum_thread',tid,'fixture',1,pub,'https://forum.arizona-rp.com/threads/'+tid+'/','Drake · Жалоба: заявление, не доказанный факт · Закрыта'))
  c.execute('INSERT INTO external_refs VALUES(?,?,?)',('forum.3630','forum_thread',tid))
  if i<=due:c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,phase,due,updated,title) VALUES(?,?,?,?,?,?,?,?)",(tid,'forum.3630','forum_thread',1,'posts' if continuation and i==1 else 'thread',NOW-9*3600,NOW-9*3600,'fixture'))
 c.commit();return c
def count(c):return c.execute("SELECT count(*) FROM forum_details WHERE phase IN ('thread','posts','post')").fetchone()[0]
class Backfill(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  base=pathlib.Path('app.py').read_bytes();assert hashlib.sha256(base).hexdigest()==BASE;cls.original=parsed(base)
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'app.py';p.write_bytes(base)
   patch=pathlib.Path('research/patches/forum-backfill-admission.patch').resolve()
   subprocess.run(['patch','-p1','--batch','--forward','-i',str(patch)],cwd=d,check=True,capture_output=True)
   raw=p.read_bytes()
   compile(raw,'app.py','exec');cls.patched=parsed(raw)
 def test_measured_shape_admits_when_queue_nonempty(self):
  with fixture(497,2691) as c:
   self.assertEqual(self.original['forum_recent_detail_candidates'](c,NOW,None),2691)
   self.assertIsNotNone(self.original['forum_detail_select_policy'](c,NOW)[0])
   # Original primary tick only backfills if this row is None.
   self.assertEqual(count(c),497)
   row,_,_=self.patched['forum_detail_select_for_tick'](c,NOW,True)
   self.assertIsNotNone(row);self.assertEqual(count(c),498)
   self.assertEqual(self.patched['forum_recent_detail_candidates'](c,NOW,None),2690)
   self.assertEqual(c.execute("SELECT value FROM counters WHERE name='forum_backfill_while_due'").fetchone()[0],1)
 def test_continuation_unchanged(self):
  with fixture(497,2,True) as c:
   row,_,lane=self.patched['forum_detail_select_for_tick'](c,NOW,True)
   self.assertEqual(row[4],'posts');self.assertEqual(lane,'continuation');self.assertEqual(count(c),497)
 def test_cap_and_nonprimary_and_empty(self):
  for due,allow,expected in [(512,True,512),(14,False,14),(0,True,1)]:
   with self.subTest(due=due,allow=allow),fixture(due,3) as c:
    self.patched['forum_detail_select_for_tick'](c,NOW,allow)
    self.assertEqual(count(c),expected)
 def test_reject_disabled_source(self):
  with fixture(2,1) as c:
   c.execute("INSERT INTO external_sources VALUES('forum.999','forum_thread',0)")
   c.execute("UPDATE external_refs SET source_id='forum.999' WHERE remote_id='1003'");c.commit()
   self.patched['forum_detail_select_for_tick'](c,NOW,True);self.assertEqual(count(c),2)
if __name__=='__main__':unittest.main()
