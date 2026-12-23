"""Known public links only: build a safe official embed-player URL on explicit
human click. Does not discover, fetch, download, transcribe, or parse TikTok.
Creator profiles remain manual links; no automated lookup or metric inference."""
import re
from urllib.parse import urlsplit, parse_qsl, urlencode
HANDLE=re.compile(r'[A-Za-z0-9_.]{2,24}')
VIDEO=re.compile(r'[1-9][0-9]{14,21}')
TRACKING_KEYS={'_t','_r','is_from_webapp','sender_device','share_app_id','share_link_id','share_item_id','timestamp','u_code','sec_user_id','utm_source','utm_medium','utm_campaign','tt_from'}

def normalize(value):
 if not isinstance(value,str) or not 1<=len(value)<=2048 or any(ord(x)<32 for x in value):raise ValueError('invalid link')
 p=urlsplit(value.strip())
 if p.scheme!='https' or p.netloc not in ('www.tiktok.com','tiktok.com') or p.fragment:raise ValueError('canonical https tiktok URL required')
 m=re.fullmatch(r'/@([A-Za-z0-9_.]{2,24})(?:/video/([1-9][0-9]{14,21}))?/?',p.path)
 if not m:raise ValueError('unsupported path; open shortened link manually')
 handle,ident=m.groups()
 if p.query:
  args=parse_qsl(p.query,keep_blank_values=True,max_num_fields=20)
  if any(k not in TRACKING_KEYS for k,v in args):raise ValueError('unexpected query')
 canonical='https://www.tiktok.com/@'+handle
 if ident:
  canonical+='/video/'+ident
  return {'provider':'tiktok','kind':'video','remote_id':ident,'public_handle':handle,'url':canonical,'embed_url':'https://www.tiktok.com/player/v1/'+ident+'?'+urlencode({'autoplay':0,'controls':1}),'status':'unverified_manual','automatic_fetch':False}
 return {'provider':'tiktok','kind':'creator','remote_id':handle.casefold(),'public_handle':handle,'url':canonical,'embed_url':None,'status':'unverified_manual','automatic_fetch':False}
