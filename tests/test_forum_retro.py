import importlib.util, pathlib, sqlite3, datetime
spec=importlib.util.spec_from_file_location('replay',pathlib.Path('research/forum-replay/replay.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
now=1798107600
date=datetime.datetime.fromtimestamp(now-100,datetime.timezone.utc).isoformat()
row=('forum_thread','12','34',1,date,'f'*64,'reply_statement')
body='Здравствуйте, ваша жалоба принята, ознакомьтесь с ответом.'
def payload(**kw):
 d=dict(id=34,thread=dict(id=12,is_closed=True),url='https://forum.arizona-rp.com/threads/12/post-34',create_date=now-100,text_content=body,html_content='<p>'+body+'</p>')
 d.update(kw);return dict(status='success',data=d)
k,s=m.evaluate(row,payload(),now);assert k=='paired' and s['v8_count']==1 and s['v7_count']==0,(k,s)
assert m.evaluate(row,payload(id=35),now)[0]=='identity'
assert m.evaluate(row,payload(thread=dict(id=12,is_closed=False)),now)[0]=='state_changed_or_unknown'
assert m.evaluate(row,payload(create_date=now-101),now)[0]=='date_changed_or_unknown'
assert m.evaluate(row,payload(html_content=''),now)[0]=='representation_missing'
k,s=m.evaluate(row,payload(html_content='<p>Жалоба отклонена.</p>'),now);assert k=='paired' and s['v8_count']==0 and s['v8_disagreement']
c=sqlite3.connect(':memory:')
c.executescript('CREATE TABLE forum_calls(seq INTEGER PRIMARY KEY,ts INTEGER);CREATE TABLE forum_budget(id INTEGER PRIMARY KEY,cooldown INTEGER);INSERT INTO forum_budget VALUES(1,0);')
assert m.reserve(c,now)==0
assert m.reserve(c,now+1)==now+15
c.execute('UPDATE forum_budget SET cooldown=?',(now+100,));c.commit()
assert m.reserve(c,now+15)==now+100
assert c.execute('SELECT count(*) FROM forum_calls').fetchone()[0]==1
print('RETRO PASS: exact dates/IDs/state, dual representation, cooldown and reservation, $0')
c.executescript("""
CREATE TABLE knowledge_forum_observations(id INTEGER PRIMARY KEY,provider TEXT,thread_id TEXT,post_id TEXT,source_revision INTEGER,source_date TEXT,token TEXT,role TEXT,shape TEXT);
CREATE TABLE forum_details(thread_id TEXT,provider TEXT,revision INTEGER,source_id TEXT,status TEXT);
CREATE TABLE external_entries(provider TEXT,remote_id TEXT,revision INTEGER);
CREATE TABLE external_sources(id TEXT,enabled INTEGER);
CREATE TABLE external_refs(source_id TEXT,provider TEXT,remote_id TEXT);
CREATE TABLE editorial_events(event_id TEXT,kind TEXT);
INSERT INTO external_sources VALUES('forum.1',1),('forum.2',0);
""")
for i,case in enumerate(('12','13','14','15','16','17')):
    sid='forum.2' if case=='15' else 'forum.1'
    c.execute('INSERT INTO forum_details VALUES(?,?,?,?,?)',(case,'forum_thread',1,sid,'Открыта' if case=='14' else 'Закрыта'))
    c.execute('INSERT INTO external_entries VALUES(?,?,?)',('forum_thread',case,2 if case=='17' else 1))
    c.execute('INSERT INTO external_refs VALUES(?,?,?)',(sid,'forum_thread',case))
    c.execute('INSERT INTO editorial_events VALUES(?,?)',('forum:'+case,'auction' if case=='16' else 'complaint'))
    for j in range(2):
        c.execute('INSERT INTO knowledge_forum_observations VALUES(?,?,?,?,?,?,?,?,?)',(i*2+j+1,'forum_thread',case,str(101+i*2+j),1,date,'f'*64,'reply_statement','both'))
pick,n=m.selected(c,now)
assert n==4 and len(pick)==4 and pick[0][1]!=pick[1][1] and {r[1] for r in pick}=={'12','13'},(pick,n)
print('RETRO SELECT PASS: closed complaint only, enabled current source, round-robin')
