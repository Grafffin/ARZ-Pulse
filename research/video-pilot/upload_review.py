#!/usr/bin/env python3
"""Upload a minimal, rights-confirmed local video review to ARZ Pulse. No media downloading."""
import argparse,getpass,json,pathlib,re,stat,sys,urllib.parse,urllib.request,urllib.error,os
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
def upload(url,token,provider,remote,revision,manifest):
 u=urllib.parse.urlsplit(url)
 if u.username or u.password or u.query or u.fragment or u.path not in ('','/'):raise ValueError('Specify only the ARZ Pulse origin')
 if u.scheme!='https' and not (u.scheme=='http' and u.hostname in ('127.0.0.1','localhost','::1')):raise ValueError('HTTPS or local SSH tunnel required')
 if not re.fullmatch(r'[a-f0-9]{16}\.[A-Za-z0-9_-]{43}',token):raise ValueError('Invalid worker token')
 body=json.dumps(dict(provider=provider,id=remote,revision=revision,confirmed=True,manifest=manifest),ensure_ascii=False).encode()
 if len(body)>65536:raise ValueError('Manifest too large')
 request=urllib.request.Request(url.rstrip('/')+'/api/video-worker/import',data=body,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Accept':'application/json'},method='POST')
 try:
  with urllib.request.build_opener(NoRedirect()).open(request,timeout=20) as r:
   result=json.loads(r.read(1024))
 except urllib.error.HTTPError as e:raise RuntimeError('HTTP '+str(e.code)) from None
 if result.get('status') not in ('imported','already_imported'):raise ValueError('Unexpected response')
 return result['status']
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--url',required=True);p.add_argument('--provider',choices=['youtube','rutube'],required=True)
 p.add_argument('--id',required=True);p.add_argument('--revision',required=True,type=int)
 p.add_argument('--manifest',required=True,type=pathlib.Path);p.add_argument('--token-file',type=pathlib.Path)
 p.add_argument('--confirm-rights',action='store_true',help='I own the media or have permission to process and share the analysis.')
 a=p.parse_args()
 if not a.confirm_rights:p.error('--confirm-rights is required')
 if a.token_file:
  st=a.token_file.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_size>128 or os.name!='nt' and (st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077):p.error('Token file must be a protected regular file')
  token=a.token_file.read_text().strip()
 else:token=getpass.getpass('Worker token: ').strip()
 if a.manifest.stat().st_size>64000:p.error('Manifest too large')
 manifest=json.loads(a.manifest.read_text())
 if manifest.get('rights') not in ('owner','permission'):p.error('Manifest rights missing')
 try:print(upload(a.url,token,a.provider,a.id,a.revision,manifest))
 except (ValueError,RuntimeError,urllib.error.URLError) as e:
  print('Upload failed:',str(e) if isinstance(e,(ValueError,RuntimeError)) else 'Network error',file=sys.stderr);return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
