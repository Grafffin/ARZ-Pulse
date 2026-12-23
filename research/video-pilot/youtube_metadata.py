"""Bounded YouTube Data API metadata pilot. No downloads, OAuth, or AI."""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE="https://youtube.googleapis.com/youtube/v3/"
CHANNEL=re.compile(r"UC[A-Za-z0-9_-]{22}")
VIDEO=re.compile(r"[A-Za-z0-9_-]{11}")
PLAYLIST=re.compile(r"[A-Za-z0-9_-]{12,80}")
LIMIT=1024*1024

class ApiError(Exception):
    pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request(method, params, key):
    if method not in ("channels","playlistItems","videos"):raise ValueError("unapproved API method")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}",key):raise ValueError("invalid or absent API key")
    url=BASE+method+"?"+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={"x-goog-api-key":key,"Accept":"application/json","User-Agent":"ARZPulse/0.1"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as res:
            raw=res.read(LIMIT+1)
        if len(raw)>LIMIT:raise ApiError("response_too_large")
        data=json.loads(raw)
    except urllib.error.HTTPError as e:
        # Never log error body, headers, request object, or raw key.
        raise ApiError(f"HTTP {e.code}") from None
    except (OSError,ValueError):
        raise ApiError("transport_or_json") from None
    if not isinstance(data,dict) or not isinstance(data.get("items"),list) or len(data["items"])>50:
        raise ApiError("unexpected_response")
    return data["items"]

def collect(channel,key,get=request):
    if not CHANNEL.fullmatch(channel):raise ValueError("invalid channel ID")
    # Resolve actual uploads playlist. Don't infer or search channel names.
    rows=get("channels",{"part":"contentDetails","id":channel,
        "fields":"items(id,contentDetails/relatedPlaylists/uploads)"},key)
    if len(rows)!=1 or rows[0].get("id")!=channel:raise ApiError("channel_not_found_or_mismatch")
    playlist=rows[0].get("contentDetails",{}).get("relatedPlaylists",{}).get("uploads","")
    if not isinstance(playlist,str) or not PLAYLIST.fullmatch(playlist):raise ApiError("invalid_uploads_playlist")
    rows=get("playlistItems",{"part":"contentDetails","playlistId":playlist,"maxResults":50,
                              "fields":"items(contentDetails/videoId)"},key)
    ids=[]
    for row in rows:
        ident=row.get("contentDetails",{}).get("videoId","")
        if not isinstance(ident,str) or not VIDEO.fullmatch(ident):raise ApiError("invalid_video_id")
        if ident not in ids:ids.append(ident)
    if not ids:return {"channel":channel,"items":[],"requests":2}
    rows=get("videos",{"part":"snippet,status","id":",".join(ids),
        "fields":"items(id,snippet(channelId,title,publishedAt),status/privacyStatus)"},key)
    items={}
    for row in rows:
        ident=row.get("id","");sn=row.get("snippet",{})
        if ident not in ids or sn.get("channelId")!=channel:raise ApiError("unexpected_video_owner_or_id")
        if row.get("status",{}).get("privacyStatus")!="public":continue
        title=sn.get("title","");pub=sn.get("publishedAt","")
        if not isinstance(title,str) or not isinstance(pub,str) or not title.strip():raise ApiError("invalid_metadata")
        items[ident]={"id":ident,"title":" ".join(title.split())[:300],"published_at":pub,
                      "url":"https://www.youtube.com/watch?v="+ident,"status":"requires_review"}
    return {"channel":channel,"items":list(items.values()),"requests":3}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("channel")
    a=p.parse_args()
    try:
        result=collect(a.channel,os.environ.get("ARZPULSE_YOUTUBE_KEY",""))
    except (ApiError,ValueError) as e:
        print(str(e),file=sys.stderr);return 1
    # Output is an ephemeral review sample, not a persistent store.
    print(json.dumps(result,ensure_ascii=False));return 0

if __name__=="__main__":sys.exit(main())
