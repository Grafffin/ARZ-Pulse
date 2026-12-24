import hashlib, importlib.util, pathlib, sqlite3, datetime
spec=importlib.util.spec_from_file_location('replay',pathlib.Path('research/forum-replay/replay.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
now=1798107600
date=datetime.datetime.fromtimestamp(now-100,datetime.timezone.utc).isoformat()
row=('forum_thread','12','34',1,date,'f'*64,'reply_statement')
body='Здравствуйте, ваша жалоба принята, ознакомьтесь с ответом.'
def digest(text):return hashlib.sha256(text.encode()).hexdigest()
row+=(digest(body),digest('\n '+body+' \n'))
def payload(**kw):
 d=dict(id=34,thread=dict(id=12,is_closed=True),url='https://forum.arizona-rp.com/threads/12/post-34',create_date=now-100,text_content=body,html_content='<p>'+body+'</p>')
 d.update(kw);return dict(status='success',data=d)
k,s=m.evaluate(row,payload(),now);assert k=='paired' and s['v8_count']==1 and s['v7_count']==0,(k,s)
assert m.evaluate(row,payload(id=35),now)[0]=='identity'
assert m.evaluate(row,payload(thread=dict(id=12,is_closed=False)),now)[0]=='state_changed_or_unknown'
assert m.evaluate(row,payload(create_date=now-101),now)[0]=='date_changed_or_unknown'
assert m.evaluate(row,payload(html_content=''),now)[0]=='representation_missing'
assert m.evaluate(row,payload(text_content='Жалоба отклонена.'),now)[0]=='content_changed_or_unknown'
assert m.evaluate(row,payload(html_content='<p>Жалоба отклонена.</p>'),now)[0]=='content_changed_or_unknown'
assert m.evaluate(row,payload(text_content='   '),now)[0]=='representation_missing'
assert m.evaluate(row,payload(url='https://[invalid'),now)[0]=='identity'
disagree=row[:-1]+(digest('\n Жалоба отклонена. \n'),)
k,s=m.evaluate(disagree,payload(html_content='<p>Жалоба отклонена.</p>'),now);assert k=='paired' and s['v8_count']==0 and s['v8_disagreement']
c=sqlite3.connect(':memory:')
c.executescript('CREATE TABLE forum_calls(seq INTEGER PRIMARY KEY,ts INTEGER);CREATE TABLE forum_budget(id INTEGER PRIMARY KEY,cooldown INTEGER);INSERT INTO forum_budget VALUES(1,0);')
assert m.reserve(c,now)==0
assert m.reserve(c,now+1)==now+15
c.execute('UPDATE forum_budget SET cooldown=?',(now+100,));c.commit()
assert m.reserve(c,now+15)==now+100
assert c.execute('SELECT count(*) FROM forum_calls').fetchone()[0]==1
print('RETRO PASS: exact dates/IDs/state, dual representation, cooldown and reservation, $0')
c.executescript("""
CREATE TABLE knowledge_forum_observations(id INTEGER PRIMARY KEY,provider TEXT,thread_id TEXT,post_id TEXT,source_revision INTEGER,source_date TEXT,token TEXT,role TEXT,shape TEXT,text_hash TEXT,visible_hash TEXT);
CREATE TABLE forum_listing_versions(thread_id TEXT,pending_since INTEGER);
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
        c.execute('INSERT INTO knowledge_forum_observations VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i*2+j+1,'forum_thread',case,str(101+i*2+j),1,date,'f'*64,'reply_statement','both',digest(body),digest('\n '+body+' \n')))
pick,n=m.selected(c,now)
assert n==4 and len(pick)==4 and pick[0][1]!=pick[1][1] and {r[1] for r in pick}=={'12','13'},(pick,n)
print('RETRO SELECT PASS: closed complaint only, enabled current source, round-robin')

chosen=pick[0]
assert m.current(c,chosen,now)
c.execute('INSERT INTO forum_listing_versions VALUES(?,1)',(chosen[1],))
assert not m.current(c,chosen,now) and chosen not in m.selected(c,now)[0]
c.commit()
assert m.reserve(c,now+200,row=chosen,window_end=now) is None
assert c.execute('SELECT count(*) FROM forum_calls').fetchone()==(1,)
c.execute('DELETE FROM forum_listing_versions')
c.execute('UPDATE external_sources SET enabled=0')
assert not m.current(c,chosen,now)
c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.1'")
assert m.current(c,chosen,now)
c.commit()
assert m.reserve(c,now+200,row=chosen,window_end=now)==0
assert c.execute('SELECT count(*) FROM forum_calls').fetchone()==(2,)
c.execute("INSERT INTO knowledge_forum_observations SELECT 99,provider,thread_id,post_id,source_revision,source_date,?,role,shape,text_hash,visible_hash FROM knowledge_forum_observations WHERE post_id=?",('a'*64,chosen[2]))
assert not m.current(c,chosen,now)
# Run the whole scheduler with a deterministic clock and no network.
import contextlib, io, sys, types
sys.path.insert(0,str(pathlib.Path.cwd()))
from quality.retro_result import parse_log
c.commit()
clock=[now+300]
def advance(seconds):clock[0]+=seconds
m.time=types.SimpleNamespace(time=lambda:clock[0],monotonic=lambda:clock[0],sleep=advance)
selection,_=m.selected(c,now)
calls=[]
def fetch(pid,key):
    calls.append(clock[0])
    item=next(r for r in selection if r[2]==pid)
    if len(calls)==1:
        # Another source becomes pending before its turn.
        c.execute('INSERT INTO forum_listing_versions VALUES(?,1)',(selection[1][1],))
        c.commit()
    return 'ok',payload(id=int(pid),thread=dict(id=int(item[1]),is_closed=True),
                        url='https://forum.arizona-rp.com/posts/'+pid)
m.get=fetch
output=io.StringIO()
with contextlib.redirect_stdout(output):m.run(c,'fixture',now,now+600)
report=parse_log(output.getvalue())
assert calls==[now+300,now+320],calls
assert report['paired']==2 and report['excluded']=={'stale_before_request':2},report
assert body not in output.getvalue() and 'fixture' not in output.getvalue()
c.execute('UPDATE forum_budget SET cooldown=?',(now+900,))
c.commit()
output=io.StringIO()
with contextlib.redirect_stdout(output):m.run(c,'fixture',now,now+600)
report=parse_log(output.getvalue())
assert report['requests']==0 and report['excluded']=={'provider_cooldown':1} and len(calls)==2
# Actual after-HTTP race: supersede the requested token while response is
# in flight. SQL reserve remains charged; parsed data never enters pairing.
c.execute('DELETE FROM forum_listing_versions')
c.execute('UPDATE forum_budget SET cooldown=0')
c.commit()
clock[0]=now+1000
selection,_=m.selected(c,now)
sent=[]
def after_http(pid,key):
    item=next(r for r in selection if r[2]==pid)
    sent.append(pid)
    if len(sent)==1:
        c.execute("INSERT INTO knowledge_forum_observations SELECT 120,provider,thread_id,post_id,source_revision,source_date,?,role,shape,text_hash,visible_hash FROM knowledge_forum_observations WHERE post_id=? ORDER BY id DESC LIMIT 1",('b'*64,pid))
        c.commit()
    return 'ok',payload(id=int(pid),thread=dict(id=int(item[1]),is_closed=True),
                        url='https://forum.arizona-rp.com/posts/'+pid)
m.get=after_http
output=io.StringIO()
with contextlib.redirect_stdout(output):m.run(c,'fixture',now,now+1800)
report=parse_log(output.getvalue())
assert report['requests']==len(selection)==len(sent)
assert report['paired']==len(selection)-1 and report['excluded']=={'stale_revision':1},report
assert report['pre_request_skips']==0 and report['post_request_exclusions']==1
assert report['unprocessed_selected']==0
c.close()
print('RETRO V2 PASS: both content hashes, pending changes, disabled source, superseded observation, after-HTTP race')
