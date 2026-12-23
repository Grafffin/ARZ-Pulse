import time
from forum_link_reference import forum_references,match_known
root='https://forum.arizona-rp.com/threads/'
assert forum_references(root+'111/')=={('111',None)}
assert forum_references('Смотрите: '+root+'aukcion-otelya.111/page-2#post-900')=={('111','900')}
assert forum_references(root+'111/post-900')=={('111','900')}
assert forum_references('('+root+'111/post-900).')=={('111','900')}
assert forum_references(root+'%D0%B0.111/')=={('111',None)}
for invalid in [root+'111/post-900#post-901',root+'111/?next=https://example.com',root+'111/evil',root+'0111/',root+'111/#unknown',root+'bad%2f.111/',root+'bad%ZZ.111/',root+'1111/x',root+'111/#post-0','https://bad.example/'+root+'111/','https://bad.example/?url='+root+'111/','https://forum.arizona-rp.com.evil/threads/111/','http://forum.arizona-rp.com/threads/111/','https://forum.arizona-rp.com@evil.example/threads/111/']:
 assert not forum_references(invalid),invalid
assert match_known(root+'111/post-900','forum:111',{'900'})==[{'thread_id':'111','post_id':'900','kind':'same_known_post','independent_confirmation':False}]
assert match_known(root+'111/post-900','forum:112',{'900'})==[]
assert match_known(root+'111/post-901','forum:111',{'900'})==[{'thread_id':'111','post_id':None,'kind':'same_thread_reference','independent_confirmation':False}]
assert match_known(root+'111/ '+root+'111/','forum:111',set())==[{'thread_id':'111','post_id':None,'kind':'same_thread_reference','independent_confirmation':False}]
assert len(forum_references(' '.join(root+str(i)+'/' for i in range(1,100))))==20
# Artificial corpus: 4000 local rows, 100 relevant links, 10 known target references.
texts=['Фиктивная игровая новость '+('описание '*30)+(root+str(100+i%10)+'/' if i%40==0 else '') for i in range(4000)]
texts=[t.replace('threads/100/','threads/111/') if i%400==0 else t for i,t in enumerate(texts)]
start=time.perf_counter(); items=[match_known(t,'forum:111',set()) for t in texts]; elapsed=(time.perf_counter()-start)*1000
assert sum(bool(i) for i in items)==10
print(f'PASS exact thread/post, no host/query/fragment confusion, bounded token cap; 4000 synthetic messages, 10 matches, {elapsed:.2f} ms (parser only)')
