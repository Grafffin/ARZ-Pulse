"""Offline prototype: exact XenForo public URL references in public TG text.
No network, no raw text output, no nickname extraction. Not in runtime.
"""
import re, urllib.parse
URL = re.compile(r'(?<![A-Za-z0-9_@/.=?&%+-])https://forum\.arizona-rp\.com/threads/[^\s<>"\'\[\](){},;]{1,512}', re.I)
THREAD = re.compile(r'/threads/(?:[A-Za-z0-9_%.-]{1,240}\.)?([1-9][0-9]{0,19})(?:/(?:post-([1-9][0-9]{0,19})/?|page-[1-9][0-9]{0,5}/?)?)?')
POST_FRAGMENT = re.compile(r'post-([1-9][0-9]{0,19})')
def forum_references(text):
    if not isinstance(text,str):return set()
    out=set()
    for match in URL.finditer(text[:16000]):
        # A clipped / truncated token is not proven. Reject noncanonical host,
        # queries, redirector URLs, invalid percent encodings, mismatching post anchors.
        if len(match.group())>=len('https://forum.arizona-rp.com/threads/')+512:continue
        parsed=urllib.parse.urlsplit(match.group())
        if parsed.scheme!='https' or parsed.netloc.lower()!='forum.arizona-rp.com' or parsed.query:continue
        if re.search(r'%(?![0-9a-fA-F]{2})',parsed.path) or re.search(r'%2[fF]|%5[cC]|%00|%3[fF]|%23',parsed.path):continue
        path=THREAD.fullmatch(parsed.path.rstrip('.!?'))
        if not path:continue
        post_id=path[2]
        if parsed.fragment:
            fragment=POST_FRAGMENT.fullmatch(parsed.fragment.rstrip('.!?'))
            if not fragment or post_id and post_id!=fragment[1]:continue
            post_id=fragment[1]
        out.add((path[1],post_id))
        if len(out)>=20:break
    return out

def match_known(text,event_id,known_post_ids):
    if not isinstance(event_id,str) or not re.fullmatch('forum:[1-9][0-9]{0,19}',event_id):return []
    known_post_ids={p for p in known_post_ids if isinstance(p,str) and re.fullmatch('[1-9][0-9]{0,19}',p)}
    thread=event_id.split(':',1)[1]
    matches=forum_references(text)
    result=[]
    for tid,pid in sorted(matches,key=lambda item:(item[0],item[1] or '')):
        if tid!=thread:continue
        result.append({'thread_id':tid,'post_id':pid if pid in known_post_ids else None,'kind':'same_known_post' if pid in known_post_ids else 'same_thread_reference','independent_confirmation':False})
    # canonical dedup, retains a thread-only citation alongside known explicit post
    return [dict(t) for t in {tuple(item.items()):None for item in result}]
