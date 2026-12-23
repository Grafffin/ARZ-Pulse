"""Pure ARZ Pulse candidate resolver; request(endpoint, params) must enforce
existing API budget and authentication. No network I/O by itself."""
import re
VID=re.compile(r'[A-Za-z0-9_-]{11}')
CID=re.compile(r'UC[A-Za-z0-9_-]{22}')
GAME=re.compile(r'arizona|аризон',re.I)
WAVE2={
 'OSTAP':('video','mw1SFIMEm2I'),'Katsu Babetape':('video','nL87ruidwCA'),
 'Baron Koron':('video','-oR5IpZ0Lyk'),'Itachi':('video','A8JtvR3xwnk'),
 'KATANA':('video','Jf0aa93BBlQ'),'Барри':('video','ORhA6z0gJds'),
 'LMIKE':('video','W2WxSE3DZLI'),'ШТОРМ':('video','p2RtDTAST24'),
 'Jellex':('video','dX_szUV_mrk'),'Mau Damiano':('id','UC8IpWxh6J1XFWjbF4lh9lVw'),
 'Venni':('id','UCYVrxVsN7ZHjIXUXlvvtqNQ')}

def batch_resolve(request,candidates,existing):
 if not 1<=len(candidates)<=50:raise ValueError('candidate count')
 videos={};ids={}
 for name,(method,value) in candidates.items():
  expected=VID if method=='video' else CID if method=='id' else None
  if expected is None or not isinstance(value,str) or not expected.fullmatch(value):raise ValueError('candidate identity')
  (videos if method=='video' else ids).setdefault(value,[]).append(name)
 result={name:('not_found','','') for name in candidates}
 matches={}
 if videos:
  rows=request('videos',{'part':'snippet,status','id':','.join(videos),'fields':'items(id,snippet(channelId,channelTitle,title),status/privacyStatus)'})
  if not isinstance(rows,list) or len(rows)>len(videos):raise ValueError('videos response')
  seen=set()
  for row in rows:
   if not isinstance(row,dict):raise ValueError('video shape')
   vid=row.get('id');snippet=row.get('snippet')
   if vid not in videos or vid in seen or not isinstance(snippet,dict):raise ValueError('video identity')
   seen.add(vid)
   cid=snippet.get('channelId');title=snippet.get('title')
   if not isinstance(cid,str) or not CID.fullmatch(cid) or not isinstance(title,str):raise ValueError('video fields')
   if row.get('status',{}).get('privacyStatus')!='public':continue
   if not GAME.search(title):
    for name in videos[vid]:result[name]=('topic_unverified','','')
    continue
   for name in videos[vid]:matches[name]=cid
 for cid,names in ids.items():
  for name in names:matches[name]=cid
 if not matches:return result
 requested=list(dict.fromkeys(matches.values()))
 rows=request('channels',{'part':'snippet,contentDetails','id':','.join(requested),'fields':'items(id,snippet/title,contentDetails/relatedPlaylists/uploads)'})
 if not isinstance(rows,list) or len(rows)>len(requested):raise ValueError('channel response')
 verified={}
 for row in rows:
  if not isinstance(row,dict):raise ValueError('channel shape')
  cid=row.get('id');title=row.get('snippet',{}).get('title');pl=row.get('contentDetails',{}).get('relatedPlaylists',{}).get('uploads')
  if cid not in requested or cid in verified or not isinstance(title,str) or not title.strip() or not isinstance(pl,str) or not re.fullmatch(r'[A-Za-z0-9_-]{12,80}',pl):raise ValueError('channel fields')
  verified[cid]=' '.join(title.split())[:120]
 seen=set(existing)
 for name,cid in matches.items():
  if cid not in verified:continue
  result[name]=('already_monitored' if cid in seen else 'resolved',cid,verified[cid])
  seen.add(cid)
 return result
