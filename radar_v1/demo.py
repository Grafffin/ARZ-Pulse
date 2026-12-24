"""Fictional burst and copy examples, generated from inputs, never live data."""
import hashlib
from . import RadarSession
NOW=1798092060

def _signal(source,origin,i):
    return dict(schema_version='signal.v1',source_id='fixture:'+source,message_id='fixture:post',revision=1,status='active',published_at=NOW-60+i,observed_at=NOW-60+i,server={'world':'pc','key':'pc:fixture'},origin_group=origin,text_hash=hashlib.sha256(b'fictional short signal').hexdigest(),evidence_refs=['evd:'+hashlib.sha256(source.encode()).hexdigest()[:24]],hype_score=38,modality='reported')
def build_radar_demo():
    out=[]
    for name,n,unique in [('Всплеск коротких сообщений',6,True),('Распространение одной публикации',10,False)]:
        rows=[_signal(('burst' if unique else 'copy')+str(i),'origin:item'+str(i if unique else 0),i) for i in range(n)]
        def ref(s):return [s['source_id'],s['message_id'],s['revision']]
        links=[dict(left=ref(rows[0]),right=ref(x),kind='native_reply' if unique else 'explicit_shared_object',object_id='fixture:object',verified=True) for x in rows[1:]]
        session=RadarSession(mode='synthetic')
        result=session.advance(dict(now=NOW,signals=rows,links=links,engagement=[]))
        out.append(dict(label=name,result=result,history=session.history))
    return dict(method='radar_v1_synthetic_preview',scenarios=out,publication_ready=False)
