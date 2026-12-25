#!/usr/bin/env python3
"""Bounded public editorial benchmark. Two known public broadcast channels only.
Read public t.me/s pages; no account, private chats, comment authors or media.
Store short source excerpts and aggregate observed counters, not article copies.
"""
import argparse,datetime,hashlib,html.parser,json,os,re,time,urllib.request,urllib.error,urllib.parse
from pathlib import Path
HANDLES=('forumnick','arizonarphot')
END=1798180152
START=END-7*86400
MAX_PAGES=12
MAX_BYTES=2000000
RISK=re.compile(r'(?i)\b(?:паспорт|снилс|номер карты|домашний адрес|адрес проживания|телефон|доксинг|деанон|реальное имя|настоящее имя|пароль|токен доступа|api[_ -]?key)\b')
REDACT=re.compile(r'(?i)https?://\S+|www\.\S+|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?<!\w)@[a-z0-9_]{3,}|(?:\+\d{1,3}[\s()-]*)?(?:\d[\s()-]*){11,}|\b\d{1,3}(?:\.\d{1,3}){3}\b')
SAFE=re.compile(r'https://(?:t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}|forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/?)|(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|vk\.com/wall-[1-9][0-9]{0,19}_[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+)')
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
def num(v):
 if not isinstance(v,str):return None
 v=''.join(v.split()).replace(',','.')
 m=re.fullmatch(r'(\d+(?:\.\d+)?)([KMB])?',v,re.I)
 if not m:return None
 return round(float(m[1])*{'':1,'K':1000,'M':1000000,'B':1000000000}[(m[2] or '').upper()])
def excerpt(v):
 if RISK.search(v):return None
 return ' '.join(REDACT.sub('[скрыто]',v).split()[:25])[:260] or None
def stamp(s):
 try:
  v=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
  return int(v.timestamp()) if v.tzinfo is not None else None
 except (ValueError,TypeError,AttributeError):return None
class Page(html.parser.HTMLParser):
 def __init__(self,handle):
  super().__init__(convert_charrefs=True);self.handle=handle;self.stack=[];self.row=None;self.rows=[]
 def active(self,mode):return any(f[2]==mode for f in self.stack)
 def handle_starttag(self,tag,attrs):
  a=dict(attrs);classes=set(a.get('class','').split());mode=None;root=False
  if self.row is None and tag=='div' and 'tgme_widget_message' in classes:
   p=a.get('data-post','')
   m=re.fullmatch(re.escape(self.handle)+r'/([1-9][0-9]{0,9})',p)
   if m:self.row={'id':int(m[1]),'text':[],'views':[],'react':[],'react_current':[],'refs':[],'date':None,'comments':[],'has_reactions':False,'edited':False};root=True
  if self.row is not None:
   if 'js-message_text' in classes:mode='text'
   elif 'tgme_widget_message_views' in classes:mode='views'
   elif 'tgme_reaction' in classes:mode='react';self.row['react_current']=[]
   elif 'tgme_widget_message_reactions' in classes:self.row['has_reactions']=True
   elif 'tgme_widget_message_comments' in classes or 'tgme_widget_message_replies' in classes:mode='comments'
   elif 'tgme_widget_message_meta' in classes:mode='meta'
   if tag=='time' and 'datetime' in a and self.active('meta'):
    self.row['date']=stamp(a['datetime'])
   if tag=='a' and self.active('text'):
    u=a.get('href','')
    if SAFE.fullmatch(u) and u not in self.row['refs']:self.row['refs'].append(u)
   if tag=='br' and self.active('text'):self.row['text'].append(' ')
  if tag not in VOID:self.stack.append((tag,root,mode))
 def handle_startendtag(self,tag,attrs):
  self.handle_starttag(tag,attrs)
  if tag not in VOID:self.handle_endtag(tag)
 def handle_data(self,data):
  if self.row is None:return
  if self.active('text'):self.row['text'].append(data)
  if self.active('views'):self.row['views'].append(data)
  if self.active('react'):self.row['react_current'].append(data)
  if self.active('comments'):self.row['comments'].append(data)
  if self.active('meta') and 'edited' in data.lower():self.row['edited']=True
 def handle_endtag(self,tag):
  i=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i][0]==tag),None)
  if i is None:return
  closing=self.stack[i:];self.stack=self.stack[:i]
  for _,root,mode in reversed(closing):
   if self.row is not None and mode=='react':
    rt=''.join(self.row['react_current']).strip()
    m=re.search(r'(\d+(?:[.,]\d+)?[KMB]?)$',rt,re.I)
    if m:self.row['react'].append(num(m[1]))
    self.row['react_current']=[]
   if root and self.row is not None:
    a=self.row;self.row=None
    tv=''.join(a['views']).strip()
    cv=''.join(a['comments']).strip()
    self.rows.append(dict(id=a['id'],published_ts=a['date'],excerpt=excerpt(''.join(a['text'])),source_refs=a['refs'][:8],view_display=tv or None,views_approx=num(tv),reaction_total_approx=sum(x for x in a['react'] if x is not None) if a['has_reactions'] and a['react'] else None,comments_display=cv or None,comments_approx=num(cv),edited=a['edited']))
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
def get(opener,url):
 with opener.open(urllib.request.Request(url,headers={'User-Agent':'ARZPulse public editorial benchmark','Accept':'text/html'}),timeout=15) as r:
  b=r.read(MAX_BYTES+1)
  if len(b)>MAX_BYTES:raise ValueError('size')
 return b.decode('utf-8','replace')
def run(out):
 opener=urllib.request.build_opener(NoRedirect());result={'schema':'public_editorial_benchmark_v1','start_ts':START,'end_ts':END,'captured_ts':int(time.time()),'channels':{},'requests':0,'publication_ready':False}
 try:
  rules=get(opener,'https://t.me/robots.txt')
  # No scraping when policy exists and disallows the exact archive.
  from urllib.robotparser import RobotFileParser
  rp=RobotFileParser();rp.parse(rules.splitlines())
  if not all(rp.can_fetch('ARZPulse',f'https://t.me/s/{h}') for h in HANDLES):raise ValueError('robots denied')
 except urllib.error.HTTPError as e:
  if e.code!=404:raise
 for h in HANDLES:
  seen={};before=None;complete=False;pages=0;reason='page_cap'
  try:
   for _ in range(MAX_PAGES):
    url=f'https://t.me/s/{h}'+('?' + urllib.parse.urlencode({'before':before}) if before else '')
    b=get(opener,url);result['requests']+=1;pages+=1
    parser=Page(h);parser.feed(b);rows=[x for x in parser.rows if x['published_ts'] is not None]
    if not rows:reason='empty_or_unparsed';break
    for x in rows:
     t=x['published_ts']
     if START<=t<=END:
      x['url']=f'https://t.me/{h}/{x["id"]}';seen.setdefault(x['id'],x)
    earliest=min(x['published_ts'] for x in rows)
    if earliest<START:complete=True;reason='reached_start';break
    nxt=min(x['id'] for x in rows)
    if before is not None and nxt>=before:reason='no_progress';break
    before=nxt
    time.sleep(1.5)
  except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,ValueError) as e:
   reason='public_access_or_rate_error';result['channels'][h]={'status':reason,'pages':pages,'complete':False,'posts':sorted(seen.values(),key=lambda x:x['published_ts'])}
   break
  result['channels'][h]={'status':reason,'pages':pages,'complete':complete,'posts':sorted(seen.values(),key=lambda x:x['published_ts'])}
 data=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
 with open(out,'xb') as f:f.write(data)
 print(json.dumps({'result':'WEEKLY_PUBLIC_BENCHMARK','requests':result['requests'],'channels':{h:{'posts':len(x['posts']),'pages':x['pages'],'complete':x['complete'],'status':x['status'],'with_views':sum(p['views_approx'] is not None for p in x['posts']),'with_reactions':sum(p['reaction_total_approx'] is not None for p in x['posts']),'with_comments':sum(p['comments_approx'] is not None for p in x['posts'])} for h,x in result['channels'].items()},'sha256':hashlib.sha256(data).hexdigest()},ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',default='/home/arzpulse-deploy/weekly-public-benchmark-2026-12-25.json');a=p.parse_args();run(Path(a.out))
