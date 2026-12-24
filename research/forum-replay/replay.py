"""Bounded retrospective case replay; no editorial/pilot write or raw export."""
import collections, datetime, hashlib, html.parser, json, os, re, sqlite3, stat, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path
DB=Path('/opt/arzpulse/data/pulse.db')
KEY=DB.parent/'forum-api.key'
BASE='https://arizona-ai.ru/api/v1/forum/post/'
LIMIT=40
WINDOW=48*3600
ID=re.compile(r'[1-9][0-9]{0,19}')
def stamp(s):
    if not isinstance(s,str) or 'T' not in s:return 0
    try:
        d=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
        return int(d.timestamp()) if d.tzinfo else 0
    except (ValueError,OverflowError):return 0
def source_stamp(s):
    if type(s) is int:return s
    if isinstance(s,str) and re.fullmatch(r'[1-9][0-9]{0,9}',s):return int(s)
    return 0
def rows(c,now,exact=None):
    c.create_function('exact_stamp',1,stamp,deterministic=True)
    clause="" if exact is None else " AND o.provider=? AND o.thread_id=? AND o.post_id=?"
    return c.execute("""SELECT o.provider,o.thread_id,o.post_id,o.source_revision,o.source_date,o.token,o.role,o.text_hash,o.visible_hash
    FROM knowledge_forum_observations o JOIN forum_details d ON d.thread_id=o.thread_id AND d.provider=o.provider AND d.revision=o.source_revision
    JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
    JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
    JOIN editorial_events ev ON ev.event_id='forum:'||o.thread_id AND ev.kind='complaint'
    WHERE o.role='reply_statement' AND o.shape='both' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
    AND o.provider IN ('forum_thread','forum_candidate')
    AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=o.provider AND r.remote_id=o.thread_id)
    AND exact_stamp(o.source_date) BETWEEN ? AND ?
    AND NOT EXISTS(SELECT 1 FROM forum_listing_versions v WHERE v.thread_id=o.thread_id AND v.pending_since>0)
    """+clause+"""
    AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i
       WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
    ORDER BY exact_stamp(o.source_date) DESC,o.id DESC LIMIT 512""",(now-WINDOW,now)+(() if exact is None else exact[:3])).fetchall()
def current(c,row,now):
    # Keep the original 48h window fixed even when reserved slots take time.
    # A new observation may supersede the token without a listing revision.
    return rows(c,now,row)==[row]

def selected(c,now):
    # Round-robin by case, avoid duplicate post IDs; exclude malformed pointers.
    by={};seen=set()
    for row in rows(c,now):
        _,tid,pid,*_=row
        if not ID.fullmatch(tid) or not ID.fullmatch(pid) or pid in seen:continue
        seen.add(pid);by.setdefault(tid,collections.deque()).append(row)
    output=[]
    while by and len(output)<LIMIT:
        for tid in list(by):
            output.append(by[tid].popleft())
            if not by[tid]:del by[tid]
            if len(output)>=LIMIT:break
    return output,len(seen)
def reserve(c,now,*,row=None,window_end=None):
    # Cooperates with the existing production 15-second request reservation.
    with c:
        c.execute('BEGIN IMMEDIATE')
        if row is not None and not current(c,row,window_end):return None
        last=c.execute('SELECT max(ts) FROM forum_calls').fetchone()[0]
        cooldown=c.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]
        due=max(cooldown,(last or 0)+15)
        if due>now:return due
        c.execute('INSERT INTO forum_calls(ts) VALUES(?)',(now,))
    return 0
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def get(pid,key):
    if not ID.fullmatch(pid):raise ValueError('post_id')
    req=urllib.request.Request(BASE+pid,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'ARZPulse/0.1 (public link metadata)'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as r:
            data=r.read(1024*1024+1)
            if len(data)>1024*1024:return 'oversize',None
            return 'ok',json.loads(data)
    except urllib.error.HTTPError as e:
        if e.code==429:
            try:delay=max(60,min(86400,int(e.headers.get('Retry-After','60'))))
            except ValueError:delay=3600
            return 'rate_limit',delay
        return 'auth' if e.code in (401,403) else 'http_other',None
    except (TimeoutError,urllib.error.URLError,OSError,ValueError):return 'network_or_schema',None
def evaluate(row,obj,now):
    provider,tid,pid,rev,date,token,role,text_hash,visible_hash=row
    if not isinstance(obj,dict) or obj.get('status')!='success' or not isinstance(obj.get('data'),dict):return 'schema',None
    d=obj['data'];thread=d.get('thread');url=d.get('url')
    if str(d.get('id'))!=pid or not isinstance(thread,dict) or str(thread.get('id'))!=tid or not isinstance(url,str):return 'identity',None
    try:u=urllib.parse.urlsplit(url)
    except ValueError:return 'identity',None
    if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or u.query or u.fragment or u.path.rstrip('/') not in ('/threads/'+tid+'/post-'+pid,'/posts/'+pid):return 'identity',None
    if thread.get('is_closed') is not True:return 'state_changed_or_unknown',None
    ts=source_stamp(d.get('create_date'))
    if not ts or ts!=stamp(date) or not now-WINDOW<=ts<=now:return 'date_changed_or_unknown',None
    raw=d.get('text_content');visible,_=forum_visible_body(d.get('html_content'),max_visible=64000)
    if not isinstance(raw,str) or not 0<len(raw)<=64000 or not raw.strip() or not isinstance(visible,str) or not visible.strip():return 'representation_missing',None
    try:
        hashes=tuple(hashlib.sha256(value.encode('utf8')).hexdigest() for value in (raw,visible))
    except UnicodeEncodeError:return 'representation_missing',None
    if hashes!=(text_hash,visible_hash):return 'content_changed_or_unknown',None
    v7,_=_forum_v7_embedded();v8,_=_forum_v8_embedded()
    a=v7(raw,visible,role,set(),set());b=v8(raw,visible,role)
    return 'paired',dict(v7_count=a['shadow_agreed'],v8_count=len(b['candidates']),v7_conflict=bool(a['conflicting_reply_mentions']),v8_conflict=b['conflict'],v8_correction=b['correction_context'],v7_disagreement=bool(a['raw_only'] or a['visible_only']),v8_disagreement=bool(b['raw_only'] or b['visible_only']))
def main():
    import fcntl  # Linux process lock; offline evaluation also runs on Windows.
    if os.geteuid()==0:raise SystemExit('Run as arzpulse, not root')
    lock=os.open('/tmp/arzpulse-forum-retro-v1.lock',os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
    ls=os.fstat(lock)
    if not stat.S_ISREG(ls.st_mode) or ls.st_uid!=os.getuid() or stat.S_IMODE(ls.st_mode)!=0o600 or ls.st_nlink!=1:raise SystemExit('Unsafe lock')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit('Replay already running')
    st=KEY.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:raise SystemExit('Key unavailable')
    key=KEY.read_text().strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',key):raise SystemExit('Key invalid')
    now=int(time.time());end=now+45*60
    c=sqlite3.connect(str(DB),timeout=3)
    try:run(c,key,now,end)
    finally:
        c.close()
        os.close(lock)

def run(c,key,now,end):
    selection,eligible=selected(c,now);counts=collections.Counter();started=0
    print(json.dumps(dict(method='forum_retro_v2',eligible_in_bounded_pool=eligible,pool_limit=512,selected=len(selection),window_hours=48),ensure_ascii=False),flush=True)
    next_request=0
    for row in selection:
        # One delay per HTTP request, not per discarded queue entry.
        delay=next_request-time.monotonic()
        if delay>0:time.sleep(delay)
        while True:
            tick=int(time.time())
            if tick>=end:counts['time_limit']+=1;break
            due=reserve(c,tick,row=row,window_end=now)
            if not due:break
            if due-tick>60:counts['provider_cooldown']+=1;break
            time.sleep(min(15,max(1,due-tick)))
        if counts['time_limit'] or counts['provider_cooldown']:break
        if due is None:
            counts['stale_before_request']+=1
            continue
        started+=1;status,obj=get(row[2],key)
        next_request=time.monotonic()+20
        if status=='rate_limit':
            with c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(int(time.time())+obj,))
            counts[status]+=1;break
        if status!='ok':
            counts[status]+=1
            if status in ('auth','network_or_schema'):break
            continue
        # Exclude changed index revision after request; no data retained.
        if not current(c,row,now):
            counts['stale_revision']+=1;continue
        result,stats=evaluate(row,obj,now);counts[result]+=1
        if stats:
            counts['v7_any']+=bool(stats['v7_count']);counts['v8_any']+=bool(stats['v8_count'])
            counts['v8_only']+=bool(stats['v8_count'] and not stats['v7_count'])
            counts['v7_only']+=bool(stats['v7_count'] and not stats['v8_count'])
            for k,v in stats.items():counts[k]+=v
        del obj
        if started%10==0:print(json.dumps(dict(progress=started,paired=counts['paired'])),flush=True)
    print(json.dumps(dict(method='forum_retro_v2',eligible_in_bounded_pool=eligible,pool_limit=512,selected=len(selection),requests=started,totals=dict(counts),authority_verified=False,publication_ready=False),ensure_ascii=False),flush=True)

# BEGIN GENERATED FORUM V7 SHADOW (build_embed.py)
# Canonical selected-source SHA256: dc53182b30a621c63e1604a6ea9293aa657f4bb4f4aa0ed72768ee94087a6d7b
def _forum_v7_embedded():
 if hasattr(_forum_v7_embedded,'_cache'):return _forum_v7_embedded._cache
 import copy, hashlib, re
 from bisect import bisect_left

 UNKNOWN_TIME = {"utc": None, "precision": "unknown", "basis": "unknown"}

 MAX_BODY = 64000

 PII = re.compile(r"(?:\b(?:https?://|www\.)[^\s]+|\b\S+@\S+|@\w+|\b(?:телефон|паспорт|адрес проживания|реальное имя|настоящее имя)\b)", re.I)

 UNSAFE = re.compile(
     r"\b(?:если|возможно|вероятно|предположительно|предполагаю|думаю|считаю|кажется|"
     r"якобы|будет|будут|могут|может|мог|могла|должен|должна|должны|"
     r"хочу|прошу|почему|цитата|написал[аи]?|сказал[аи]?|сообщил[аи]?|"
     r"говорил[аи]?|ранее|прежде|первоначально|впоследствии|раньше)\b"
 )

 REPORTED_HEADING = re.compile(r"(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|вопрос|пример|шаблон)\b[^:\n]{0,80}:")

 REQUEST_APPEAL = re.compile(r"прошу\s+(?:пересмотреть\s+(?:блокировку|бан|наказание)|снять\s+(?:блокировку|бан|наказание)|разбанить(?:\s+меня)?)\Z")

 RULE = r"(?:пункт(?:а|у|ом|е)?|п\.)\s*(?:правил\s+)?([1-9]\d{0,2}(?:\.\d{1,3}){1,3})(?![\w.])"

 RULE_RX = re.compile(r"(?<!\w)" + RULE)

 KIND_NOUN = r"(?:бан(?:а)?|блокировк[ауеи]|мут(?:а)?|деморган(?:а)?|предупреждени[ея]|варн(?:а)?)"

 VERB = r"(?:забанили|заблокировали|замутили|посадили\s+в\s+деморган|выдали\s+предупреждение|выдали\s+варн)"

 PAST = r"(?:забанен[ао]?|заблокирован[ао]?|замутен[ао]?|предупрежден[ао]?)"

 DURATION = re.compile(r"^(?:на\s+)?(?P<n>[1-9]\d{0,5})\s*(?P<u>минут(?:а|ы|у)?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=\s|$)")

 PERMANENT = re.compile(r"^(?:на\s+)?(?:навсегда|пожизненно|бессрочно|бессрочная|бессрочный)(?=\s|$)")

 REASONS = (
     (r"использование\s+читов|читы|чит(?:ов)?", "использование читов"),
     (r"оскорбление\s+игрока|оскорбления\s+игроков|оскорбление", "оскорбление"),
     (r"нарушение\s+правил\s+игры|нарушение\s+правил", "нарушение правил игры"),
     (r"флуд", "флуд"),
     (r"дм|deathmatch", "DM"),
     (r"рк|revenge\s+kill", "RK"),
     (r"мг|metagaming", "MG"),
     (r"пг|powergaming", "PG"),
     (r"нрп|non\s*rp|nonrp", "NonRP"),
     (r"помеха\s+игровому\s+процессу", "помеха игровому процессу"),
     (r"использование\s+багов|багоюз", "использование багов"),
 )

 DECISIONS = (
     (r"(?:ваша |данная )?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично", "partial", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:не принята к рассмотрению(?: из-за оформления)?|возвращена на (?:дооформление|доработку))", "procedural", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:принята|одобрена|удовлетворена)|по (?:вашей )?(?:жалобе|обращению) принято положительное решение", "accepted", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:отклонена|оставлена без удовлетворения)|по (?:вашей )?(?:жалобе|обращению) принято отрицательное решение", "rejected", "complaint"),
     (r"в\s+(?:жалобе|разбане|апелляции|пересмотре|удовлетворении (?:жалобы|обращения))\s+отказано", "rejected", "complaint"),
     (r"(?:наказание|блокировка|бан)\s+(?:выдан[ао]? (?:верно|корректно|правомерно|по правилам|согласно правилам)|(?:остается|оставлен[ао]?) в силе)", "upheld", "sanction"),
     (r"(?:наказание|блокировка(?: аккаунта)?|бан)\s+(?:снят[ао]?|отменен[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт) разблокирован", "revoked", "sanction"),
     (r"(?:наказание|блокировка|бан)\s+(?:изменен[ао]?|пересмотрен[ао]?)|срок наказания изменен", "changed", "sanction"),
     (r"тема рассмотрена без вынесения решения", "no_decision", "complaint"),
 )

 APPEALS = (
     (r"(?:я\s+)?подал[аи]?\s+(?:апелляцию|жалобу на (?:бан|блокировку|наказание))|апелляция подана", "filed"),
     (r"апелляция\s+(?:получена|зарегистрирована|принята к рассмотрению)|ваша апелляция получена", "acknowledged"),
     (r"апелляция\s+(?:рассматривается|на рассмотрении|находится на рассмотрении)", "reviewing"),
     (r"апелляция рассмотрена|по апелляции принято решение", "resolved"),
     (r"(?:я\s+)?отозвал[аи]?\s+апелляцию|апелляция отозвана", "withdrawn"),
 )

 def _n(text):
     return " ".join(text.casefold().replace("ё", "е").split()).strip()

 def _quote_intervals(text):
     """Mask explicit quotation and hidden markup; malformed markers fail closed."""
     intervals = []
     # We accept two plain/visible representations only. Treat any markup as
     # an unsupported representation rather than accidentally matching hidden text.
     if re.search(r"<\s*/?\s*[a-z][^>]*>|\[(?:/?quote|/?spoiler|/?code|/?hide)\b", text, re.I):
         return None
     opening = {"«": "»", "“": "”", "„": "“", '"': '"'}
     stack = []
     for i, ch in enumerate(text):
         if stack and ch == stack[-1][1]:
             start, _ = stack.pop()
             if not stack:
                 intervals.append((start, i + 1))
         elif ch in opening:
             stack.append((i, opening[ch]))
         elif ch in ("»", "”"):
             return None
     return None if stack else intervals

 def _sentences(text):
     intervals = _quote_intervals(text)
     if intervals is None:
         return []
     # Quoted content can contain punctuation and newlines. Keep the boundaries
     # of every original clause and only emit direct, unquoted spans.
     spans = []
     start = 0
     for i, ch in enumerate(text):
         if ch not in ".!?;\r\n":
             continue
         if ch == ".":
             if i > 0 and i + 1 < len(text) and text[i - 1].isdigit() and text[i + 1].isdigit():
                 continue
             if re.search(r"(?i)(?<!\w)п$", text[max(0, i - 2):i]) and re.match(r"\s*\d", text[i + 1:]):
                 continue
         spans.append((start, i + 1))
         start = i + 1
     spans.append((start, len(text)))
     out = []
     starts = [a for a, _ in intervals]
     heading = REPORTED_HEADING.search(text)
     for a, b in spans:
         raw = text[a:b]
         a += len(raw) - len(raw.lstrip())
         b -= len(raw) - len(raw.rstrip())
         if b <= a:
             continue
         raw = text[a:b]
         quote_i = bisect_left(starts, b) - 1
         if len(raw) > 320 or raw.endswith("?") or (quote_i >= 0 and a < intervals[quote_i][1]):
             continue
         key = _n(raw.rstrip(".!;"))
         if not key or (UNSAFE.search(key) and not REQUEST_APPEAL.fullmatch(key)) or PII.search(raw):
             continue
         # A reported-speech heading (even in a prior line) invalidates the
         # extraction rather than guessing where someone else's quotation ends.
         if heading and heading.start() < b:
             continue
         out.append((key, a, b))
     return out

 def _kind(word):
     if word.startswith(("бан", "блокиров", "забан", "заблокир")):
         return "ban"
     if word.startswith(("мут", "замут")):
         return "mute"
     if "деморган" in word:
         return "jail"
     if "предупрежд" in word or "варн" in word:
         return "warn"
     return None

 def _sanction(key):
     # Anchors are deliberately case-local: a third person's explicit sanction
     # can only be attached when the caller scoped the statement to this subject.
     # A bare noun without duration or imposition verb is not a sanction claim.
     patterns = (
         (rf"^(?:меня\s+)?(?P<word>{VERB})(?:\s+(?P<tail>.+))?$", True, False),
         (rf"^(?P<target>(?:игрок|аккаунт|персонаж)\s+)?(?P<word>{PAST})(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?:я\s+)?получил[аи]?\s+(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, False),
         (rf"^(?:выдан[ао]?\s+)(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?P<word>{KIND_NOUN})\s+(?:выдан[ао]?|назначен[ао]?)(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?P<word>{KIND_NOUN})\s+(?P<tail>.+)$", False, False),
     )
     for prefix in ("суть жалобы: ", "заявление: в игре ", "заявление: ", "в игре "):
         if key.startswith(prefix):
             key = key[len(prefix):]
             break
     if re.search(r"\b(?:не|без|но|однако|вместо|либо|или|снят[ао]?|отменен[ао]?|аннулирован[ао]?)\b", key):
         return None
     for pattern, explicit, authorizable in patterns:
         m = re.fullmatch(pattern, key)
         if not m:
             continue
         kind = _kind(m.group("word"))
         if not kind:
             continue
         tail = m.group("tail") or ""
         duration = unit = None
         dm = DURATION.match(tail)
         pm = PERMANENT.match(tail)
         if dm:
             duration = int(dm["n"])
             if not 1 <= duration <= 999999:
                 continue
             u = dm["u"]
             unit = "minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
             tail = tail[dm.end():].strip()
         elif pm:
             unit = "permanent"
             tail = tail[pm.end():].strip()
         elif not explicit:
             continue
         reason = None
         rule_ids = []
         # Accept a short explicit reason and/or numbered rule citation. A tail
         # describing uncertainty or another event is not a direct sanction.
         tail = tail.lstrip(" ,:—-")
         if tail:
             # optional "по пункту 2.3" or "по п. 2.3" anywhere in the suffix
             rm = re.search(r"\b(?:по\s+)?" + RULE, tail)
             if rm:
                 rule_ids.append(rm[1])
                 tail = (tail[:rm.start()] + " " + tail[rm.end():]).strip(" ,:—-")
             if tail.startswith("за "):
                 phrase = tail[3:].strip()
                 if not phrase or len(phrase) > 100 or any(ch in phrase for ch in ",:;"):
                     continue
                 # Unknown reasons remain unknown. Never save the arbitrary
                 # suffix or a real person's information.
                 for pat, label in REASONS:
                     if re.fullmatch(pat, phrase):
                         reason = label
                         break
             elif tail:
                 continue
         return (dict(kind=kind, duration_value=duration, duration_unit=unit,
                      reason_game=reason), authorizable and ("target" not in m.groupdict() or bool(m.group("target"))), rule_ids)
     return None

 def _parse(key, source_role):
     """Yield (predicate, value, explicit_direct, modality hint)."""
     if REQUEST_APPEAL.fullmatch(key):
         # A request signals an appeal candidate, not proof it was filed.
         return [("appeal", {"state": "unknown", "case_link": None}, False, "statement")]
     correction_marker = False
     for prefix in ("после пересмотра ", "после рассмотрения апелляции "):
         if key.startswith(prefix):
             key = key[len(prefix):]
             correction_marker = True
             break
     for pattern, outcome, scope in DECISIONS:
         if re.fullmatch(pattern, key):
             return [("decision", {"outcome": outcome, "scope": scope}, True,
                      "correction" if correction_marker or outcome in ("revoked", "changed") else "statement")]
     if correction_marker:
         return []
     for pattern, state in APPEALS:
         if re.fullmatch(pattern, key):
             return [("appeal", {"state": state, "case_link": None}, key.startswith(("апелляция ", "ваша апелляция ", "по апелляции ")), "statement")]
     # Some dispositions are too ambiguous to promote. "Бан ошибочный" is
     # not an annulment; "закрыто" is not a decision. Bare "отказано" is ambiguous.
     if key in ("закрыто", "рассмотрено", "одобрено", "отказано", "жалоба рассмотрена",
                "тема рассмотрена"):
         return []
     sanction = _sanction(key)
     out = []
     if sanction:
         value, explicit, rule_ids = sanction
         out.append(("sanction", value, explicit, "statement"))
         # Rule citation remains a reference, even in a verified statement.
         for rule_id in rule_ids:
             out.append(("rule", _rule_value(rule_id), False, "reference"))
         return out
     # Standalone rule citations must be explicit and not a hypothetical
     # reference (the general guard already rejects questions/future/quotes).
     m = re.fullmatch(r"(?:(?:пункт нарушения|правило|нарушение)\s*:\s*|по\s+|согласно\s+|нарушение\s+)?" + RULE, key)
     if m and "не" not in key.split():
         return [("rule", _rule_value(m[1]), False, "reference")]
     return []

 def _rule_value(rule_id):
     return dict(rule_id=rule_id, version=None, effective_from=copy.deepcopy(UNKNOWN_TIME),
                 effective_to=copy.deepcopy(UNKNOWN_TIME), comparison="not_checked")

 VERSION="forum_k1_shadow_v7"

 REASON_LABELS={label for _,label in REASONS}

 ROLES={"original_statement","reply_statement"}

 SANCTIONS={"ban","mute","jail","warn"}

 OUTCOMES={"partial","procedural","accepted","rejected","upheld","revoked","changed","no_decision"}

 APPEAL={"unknown","filed","acknowledged","reviewing","resolved","withdrawn"}

 MAX_FACTS=48

 def extract_mentions(text,role):
     if role not in ROLES or not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return {}
     out={}
     def emit(kind,value,a,b):
         if len(out)>=MAX_FACTS:return
         key=(kind,value)
         if key not in out:out[key]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
     for key,a,b in _sentences(text):
         for predicate,v,explicit,hint in _parse(key,role):
             if predicate=="sanction":
                 k=v.get("kind")
                 if k not in SANCTIONS:continue
                 emit("sanction_kind_mentioned",k,a,b)
                 duration=v.get("duration_value");unit=v.get("duration_unit")
                 if type(duration) is int and 1<=duration<=999999 and unit in ("minutes","hours","days"):
                     emit("penalty_duration_mentioned",f"{k}:{duration}:{unit}",a,b)
                 elif duration is None and unit=="permanent":
                     emit("penalty_permanent_mentioned",k,a,b)
                 reason=v.get("reason_game")
                 if reason in REASON_LABELS:emit("penalty_game_reason_mentioned",reason,a,b)
             elif predicate=="rule":
                 rule=v.get("rule_id")
                 if isinstance(rule,str) and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",rule):emit("rule_reference_mentioned",rule,a,b)
             elif predicate=="appeal":
                 state=v.get("state")
                 if state in APPEAL:emit("appeal_state_mentioned","requested_or_unknown" if state=="unknown" else state,a,b)
             elif predicate=="decision":
                 outcome=v.get("outcome");scope=v.get("scope")
                 if outcome in OUTCOMES and scope in ("complaint","sanction"):
                     # A claimant can report a decision; reply phrasing is still
                     # only an observed statement, not verified authority.
                     emit("reply_decision_mentioned" if role=="reply_statement" else "original_decision_mentioned",scope+":"+outcome,a,b)
                     if hint=="correction":emit("correction_wording_mentioned",scope+":"+outcome,a,b)
     return out

 def compare(raw,visible,role,legacy_a=None,legacy_b=None):
     old=set(legacy_a or ())&set(legacy_b or ())
     a=extract_mentions(raw,role);b=extract_mentions(visible,role);agreed=set(a)&set(b)
     # Preserve all contradictory mentions, no automatic latest/strongest decision.
     outcomes={v for k,v in agreed if k=="reply_decision_mentioned"}
     conflict=any(len({v.split(":")[1] for v in outcomes if v.startswith(s+":")})>1 for s in ("complaint","sanction"))
     facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                 visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
     return dict(version=VERSION,role=role,legacy_agreed=len(old),shadow_agreed=len(agreed),shadow_new=len(agreed-old),
                 raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),conflicting_reply_mentions=conflict,
                 facts=facts,authority_verified=False,publication_ready=False)
 _forum_v7_embedded._cache=(compare,VERSION)
 return _forum_v7_embedded._cache

# BEGIN GENERATED FORUM V8 SHADOW (build_embed.py)
# Canonical selected-source SHA256: 7b5888822c19c9b8b57259d2e21411ac9f812424f947eef9fecf6ef3d7ed0c79
def _forum_v8_embedded():
 if hasattr(_forum_v8_embedded,'_cache'):return _forum_v8_embedded._cache
 import copy, hashlib, re
 from bisect import bisect_left

 MAX_BODY = 64000

 PII = re.compile(r"(?:\b(?:https?://|www\.)[^\s]+|\b\S+@\S+|@\w+|\b(?:телефон|паспорт|адрес проживания|реальное имя|настоящее имя)\b)", re.I)

 REPORTED_HEADING = re.compile(r"(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|вопрос|пример|шаблон)\b[^:\n]{0,80}:")

 def _quote_intervals(text):
     """Mask explicit quotation and hidden markup; malformed markers fail closed."""
     intervals = []
     # We accept two plain/visible representations only. Treat any markup as
     # an unsupported representation rather than accidentally matching hidden text.
     if re.search(r"<\s*/?\s*[a-z][^>]*>|\[(?:/?quote|/?spoiler|/?code|/?hide)\b", text, re.I):
         return None
     opening = {"«": "»", "“": "”", "„": "“", '"': '"'}
     stack = []
     for i, ch in enumerate(text):
         if stack and ch == stack[-1][1]:
             start, _ = stack.pop()
             if not stack:
                 intervals.append((start, i + 1))
         elif ch in opening:
             stack.append((i, opening[ch]))
         elif ch in ("»", "”"):
             return None
     return None if stack else intervals

 VERSION="forum_candidate_v8"

 ROLES={"original_statement","reply_statement"}

 MAX_FACTS=48

 UNSAFE=re.compile(r"\b(?:если|возможно|вероятно|предположительно|кажется|думаю|считаю|предполагаю|якобы|по слухам|будет|будут|должен|должна|должны|мог[лаи]?|могут|может|прошу|хочу|почему|сказал[аи]?|написал[аи]?|сообщил[аи]?|ответил[аи]?|цитат[ауы]|ранее|прежде|первоначально|впоследствии|раньше|но|однако|после пересмотра)\b",re.I)

 CORRECTION_CONTEXT=re.compile(r"\b(?:ранее|прежде|первоначально|после пересмотра|решение\s+(?:изменено|отменено|пересмотрено)|исправление|не\s+окончательное)\b",re.I)

 GREETING=re.compile(r"^(?:(?:здравствуйте|добрый день|добрый вечер|доброе утро|приветствую|уважаемый игрок)\s*[,!—:;-]\s*)",re.I)

 RULES=(
  ("complaint_partial",r"(?:ваша\s+|данная\s+)?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично"),
  ("complaint_accepted",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:принята|одобрена|удовлетворена)|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+положительное\s+решение"),
  ("complaint_rejected",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:отклонена|оставлена\s+без\s+удовлетворения)|в\s+удовлетворении\s+(?:жалобы|обращения)\s+отказано|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+отрицательное\s+решение"),
  ("sanction_upheld",r"(?:наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:выдан[ао]?\s+(?:верно|корректно|правомерно|по правилам)|(?:оста[её]тся|оставлен[ао]?)\s+в\s+силе)"),
  ("sanction_revoked",r"(?:наказание|блокировка(?:\s+аккаунта)?|бан)\s+(?:был[ао]?\s+)?(?:снят[ао]?|отменен[ао]?|отменён[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт|персонаж)\s+разблокирован[ао]?"),
  ("sanction_changed",r"(?:срок\s+наказания|наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:уменьшен[ао]?|сокращен[ао]?|сокращён[ао]?|изменен[ао]?|изменён[ао]?)"),
  ("procedure_returned",r"(?:ваша\s+)?жалоба\s+(?:не\s+(?:принята\s+к\s+рассмотрению|соответствует\s+форме)|оформлена\s+(?:неверно|некорректно)|возвращена\s+на\s+(?:доработку|дооформление))|(?:переоформите|оформите)\s+жалобу\s+по\s+форме"),
  ("no_violation_wording",r"(?:в\s+ходе\s+проверки\s+)?нарушений(?:\s+в\s+действиях\s+администратора)?\s+не\s+(?:обнаружено|выявлено)"),
  ("evidence_provided_wording",r"(?:администратор\s+)?доказательства\s+(?:были\s+)?(?:предоставлены|приложены|переданы)|администратор\s+(?:предоставил|приложил|передал)\s+доказательства"),
  ("evidence_missing_wording",r"доказательства\s+(?:отсутствуют|не\s+предоставлены)"),
  ("appeal_review_wording",r"апелляция\s+(?:находится\s+на\s+рассмотрении|рассматривается|принята\s+к\s+рассмотрению)"),
 )

 COMPILED=tuple((label,re.compile(r"^(?:"+rx+r")(?=$|[\s]*[,;:—-])",re.I)) for label,rx in RULES)

 SANCTION=re.compile(r"^(?:(?:мне|игроку|персонажу)\s+(?:был[ао]?\s+)?выдан[ао]?\s+(?P<noun>бан|блокировка|мут|деморган|варн)|(?:меня|игрока|персонажа|аккаунт)\s+(?P<verb>забанили|заблокировали|замутили)|(?:игрок|персонаж|аккаунт)\s+(?:был[ао]?\s+)?(?P<past>забанен[ао]?|заблокирован[ао]?|замутен[ао]?)|(?P<bare>бан|блокировка|мут|деморган|варн)\s+(?:был[ао]?\s+)?(?:выдан[ао]?|назначен[ао]?))\s+на\s+(?P<n>[1-9][0-9]{0,5})\s*(?P<u>минут[ауы]?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=$|[\s,;:—-])",re.I)

 def _segments(text):
     if not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return []
     qi=_quote_intervals(text)
     if qi is None:return []
     starts=[a for a,_ in qi];spans=[];start=0
     for i,ch in enumerate(text):
         if ch not in ".!?;\r\n":continue
         if ch=="." and i and i+1<len(text) and text[i-1].isdigit() and text[i+1].isdigit():continue
         if ch=="." and re.search(r"(?i)(?<!\w)п$",text[max(0,i-2):i]) and re.match(r"\s*\d",text[i+1:]):continue
         spans.append((start,i+1));start=i+1
     spans.append((start,len(text)))
     heading=REPORTED_HEADING.search(text)
     out=[]
     for a,b in spans:
         raw=text[a:b];a+=len(raw)-len(raw.lstrip());b-=len(raw)-len(raw.rstrip())
         if b<=a or b-a>512:continue
         raw=text[a:b]
         q=bisect_left(starts,b)-1
         if q>=0 and a<qi[q][1] or raw.endswith("?") or PII.search(raw) or UNSAFE.search(raw) or heading and heading.start()<b:continue
         # Strip only punctuation at segment end, not arbitrary suffixes.
         clean=raw.rstrip(".!;\r\n ")
         g=GREETING.match(clean)
         if g:
             a+=g.end();clean=clean[g.end():]
         if clean:out.append((clean,a))
     return out

 def _kind(word):
     w=word.casefold()
     if w.startswith(("бан","забан","блокиров","заблокир")):return "ban"
     if w.startswith(("мут","замут")):return "mute"
     if w=="деморган":return "jail"
     if w=="варн":return "warn"

 def extract(text,role):
     if role not in ROLES:return {}
     out={}
     def emit(kind,value,a,b):
         k=(kind,value)
         if k not in out and len(out)<MAX_FACTS:out[k]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
     for part,a in _segments(text):
         # Do not match a negated decision via a positive prefix. Known
         # explicitly negative procedural/no-violation/evidence patterns only.
         neg=bool(re.search(r"\b(?:не|ни)\b",part,re.I))
         for label,rx in COMPILED:
             if neg and label not in ("procedure_returned","no_violation_wording","evidence_missing_wording"):continue
             m=rx.match(part)
             if m:emit("candidate_clause",label,a,a+m.end());break
         if not neg:
             m=SANCTION.match(part)
             if m:
                 k=_kind(m["noun"] or m["verb"] or m["past"] or m["bare"]);u=m["u"].casefold()
                 unit="minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
                 if k:emit("candidate_sanction_duration",f"{k}:{int(m['n'])}:{unit}",a,a+m.end())
     return out

 def compare(raw,visible,role):
     a=extract(raw,role);b=extract(visible,role);agreed=set(a)&set(b)
     labels={v for k,v in agreed if k=="candidate_clause"}
     conflicts=({"complaint_accepted","complaint_rejected"}<=labels or {"sanction_upheld","sanction_revoked"}<=labels)
     facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                 visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
     return dict(version=VERSION,role=role,candidates=facts,raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),
                 conflict=conflicts,correction_context=bool(any(isinstance(t,str) and CORRECTION_CONTEXT.search(t) for t in (raw,visible))),authority_verified=False,publication_ready=False)
 _forum_v8_embedded._cache=(compare,VERSION)
 return _forum_v8_embedded._cache

def forum_visible_body(body,max_visible=8000):
 # Bounded parsing of the same API response: exclude quotes, signatures,
 # code/spoilers and hidden content. Not a second source or role verification.
 if not isinstance(body,str) or not body.strip():return None,False
 if len(body)>64000:return None,False
 class Visible(html.parser.HTMLParser):
  VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
  BLOCK={'blockquote','script','style','template','pre','code','noscript'}
  def __init__(self):super().__init__(convert_charrefs=True);self.stack=[];self.parts=[];self.excluded=False;self.size=0;self.overflow=False
  def handle_starttag(self,tag,attrs):
   if len(self.stack)>=80:self.overflow=True;return
   attrs=dict(attrs);cls=' '.join((attrs.get('class') or '',attrs.get('data-type') or '')).casefold()
   css=(attrs.get('style') or '').replace(' ','').casefold()
   hidden=(tag in self.BLOCK or any(t in cls for t in ('quote','signature','spoiler','bbcodeblock--code')) or
    'hidden' in attrs or attrs.get('aria-hidden')=='true' or 'display:none' in css or 'visibility:hidden' in css)
   if hidden:self.excluded=True
   skip=hidden or bool(self.stack and self.stack[-1][1])
   if tag not in self.VOID:self.stack.append((tag,skip))
   if not skip:self.handle_data('\n' if tag in ('p','div','br','li','section','article') else ' ')
  def handle_startendtag(self,tag,attrs):
   self.handle_starttag(tag,attrs)
   if tag not in self.VOID:self.handle_endtag(tag)
  def handle_endtag(self,tag):
   for i in range(len(self.stack)-1,-1,-1):
    if self.stack[i][0]==tag:
     del self.stack[i:];break
   if not self.stack or not self.stack[-1][1]:self.handle_data('\n' if tag in ('p','div','li','section','article') else ' ')
  def handle_data(self,data):
   if self.stack and self.stack[-1][1]:return
   if self.size+len(data)>max_visible:self.overflow=True;return
   self.size+=len(data);self.parts.append(data)
 p=Visible()
 try:p.feed(body);p.close()
 except (ValueError,TypeError,RecursionError):return None,False
 if p.overflow:return None,p.excluded
 return ' '.join(p.parts),p.excluded

if __name__=="__main__":main()
