"""Offline EventV1 store. No I/O, network, raw content or publication."""
import copy
import hashlib
import json
import re

MAX_TIME = 4102444800
MAX_REV = 2147483647
MAX_MEMBERS = 200
MAX_EVIDENCE = 200
MAX_GAP = 30 * 86400
SOURCE = re.compile(r"^[a-z][a-z0-9_.:-]{2,127}$")
EVIDENCE = re.compile(r"^evd:[a-z0-9_-]{3,64}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
EXACT = {"native_reply", "native_link", "scoped_object"}
CANDIDATE = EXACT | {"similar_text", "same_nickname"}
FIELDS = {"schema_version", "source_id", "message_id", "revision", "status",
          "published_at", "observed_at", "server", "origin_group", "text_hash",
          "evidence_refs", "hype_score", "modality"}


def _int(v, low, high):
    return type(v) is int and low <= v <= high


def _canonical(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _key(value):
    if isinstance(value, dict):
        return value["source_id"], value["message_id"]
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return tuple(value)
    raise ValueError("bad source key")


def _ref(k, rev):
    return dict(source_id=k[0], message_id=k[1], revision=rev)


def _event_id(k):
    return "event:" + hashlib.sha256(_canonical(["event.v1", *k]).encode()).hexdigest()[:32]


def _valid_signal(s, now):
    def check(ok, message):
        if not ok:
            raise ValueError(message)
    check(isinstance(s, dict) and set(s) == FIELDS, "invalid signal shape")
    check(s["schema_version"] == "signal.v1", "bad schema version")
    check(isinstance(s["source_id"], str) and SOURCE.fullmatch(s["source_id"]), "bad source_id")
    check(isinstance(s["message_id"], str) and 1 <= len(s["message_id"]) <= 128, "bad message_id")
    check(_int(s["revision"], 1, MAX_REV), "bad revision")
    check(s["status"] in ("active", "edited", "deleted"), "bad status")
    check(_int(s["observed_at"], 0, now), "bad observation time")
    p = s["published_at"]
    check(p is None or _int(p, 0, s["observed_at"]), "bad publication time")
    server = s["server"]
    check(server is None or (isinstance(server, dict) and set(server) == {"world","key"}
          and server["world"] in ("pc","mobile") and isinstance(server["key"], str)
          and 1 <= len(server["key"]) <= 64), "bad server")
    origin = s["origin_group"]
    check(origin is None or (isinstance(origin, str) and SOURCE.fullmatch(origin)), "bad origin")
    h = s["text_hash"]
    check(h is None or (isinstance(h, str) and HASH.fullmatch(h)), "bad hash")
    refs = s["evidence_refs"]
    check(isinstance(refs, list) and len(refs) <= 40 and all(isinstance(x, str) and EVIDENCE.fullmatch(x) for x in refs) and len(refs) == len(set(refs)), "bad evidence refs")
    score = s["hype_score"]
    check(score is None or _int(score, 0, 100), "bad hype score")
    check(s["modality"] in ("reported","allegation","opinion","announcement","correction","reference","unknown"), "bad modality")
    check(s["status"] != "deleted" or (h is None and score is None and not refs), "tombstone payload")


def _canonical_signal(s):
    s = copy.deepcopy(s)
    s["evidence_refs"] = sorted(s["evidence_refs"])
    return s


class EventStore:
    """In-memory deterministic transaction journal, serializable/replayable via dump/load.

    Relationship authority is supplied by an upstream source-native adapter, NOT inferred.
    A common object key alone never verifies a relationship.
    """
    VERSION = "event-store.v1"

    def __init__(self):
        self._signals = {}
        self._objects = {}
        self._input_objects = {}
        self._first = {}
        self._order = {}
        self._links = {}
        self._events = {}
        self._redirects = {}
        self._conflicts = {}
        self._journal = []
        self._now = 0
        self._reviews = set()

    @property
    def journal(self):
        return copy.deepcopy(self._journal)

    def events(self, include_withdrawn=True):
        return [copy.deepcopy(v) for _,v in sorted(self._events.items())
                if include_withdrawn or v["state"] != "withdrawn"]

    def signals(self):
        """Current SignalV1s, including terminal tombstones; defensive copy."""
        return [copy.deepcopy(self._signals[k]) for k in sorted(self._signals)]

    def redirects(self):
        return copy.deepcopy(self._redirects)

    def _time(self, now):
        if not _int(now, self._now, MAX_TIME):
            raise ValueError("non-monotonic operation time")

    def _record(self, op, args, now, result):
        self._journal.append({"op":op, "args":copy.deepcopy(args), "now":now,
                              "result":copy.deepcopy(result)})
        self._now = now

    def ingest(self, signal, *, now, object_key=None):
        self._time(now)
        _valid_signal(signal, now)
        if object_key is not None and (not isinstance(object_key,str) or not SOURCE.fullmatch(object_key)):
            raise ValueError("object key must be opaque scoped source identifier")
        s = _canonical_signal(signal)
        k = _key(s)
        old = self._signals.get(k)
        if old:
            if s["revision"] < old["revision"] or old["status"] == "deleted" and s["status"] != "deleted":
                return {"status":"stale", "event_id":_event_id(k)}
            if s["revision"] == old["revision"]:
                # Transport observation and hype can differ without source content change.
                ignored = {"observed_at","hype_score"}
                if all(s[x] == old[x] for x in FIELDS - ignored) and self._input_objects[k] == object_key:
                    return {"status":"duplicate", "event_id":_event_id(k)}
                return {"status":"revision_conflict", "event_id":_event_id(k)}
        before = self._state()
        if old:
            self._reviews.add(k)
            self._invalidate(k)
        else:
            self._first[k] = s["observed_at"]
            self._order[k] = len(self._order)
        self._signals[k] = s
        self._input_objects[k] = object_key
        self._refresh_objects()
        self._rebuild(now)
        result = {"status":"accepted", "event_id":self._owner(k), "changes":self._delta(before)}
        self._record("ingest", {"signal":s,"object_key":object_key}, now, result)
        return result

    def _refresh_objects(self):
        # Source-native ingest keys plus still-current attested links only.
        self._objects = self._input_objects.copy()
        for pair,link in self._links.items():
            key=link.get("object_key")
            if key is not None:
                for k in pair:
                    self._objects[k]=key

    def _invalidate(self, k):
        for pair in list(self._links):
            if k in pair:
                self._reviews.update(pair)
                del self._links[pair]
        # Only current exact revisions are represented in conflict rows.
        for pair in list(self._conflicts):
            if k in pair:
                del self._conflicts[pair]

    def _active(self, k):
        return k in self._signals and self._signals[k]["status"] != "deleted"

    def _exact(self, r):
        try:
            k = _key(r)
            if not isinstance(r,dict) or set(r) != {"source_id","message_id","revision"} or not self._active(k):
                return None
            if not _int(r["revision"],1,MAX_REV) or r["revision"] != self._signals[k]["revision"]:
                return None
            return k
        except (KeyError, TypeError, ValueError):
            return None

    def _owner(self, k):
        eid = _event_id(k)
        return self._redirects.get(eid,eid)

    def _components(self):
        adjacency = {k:set() for k in self._signals if self._active(k)}
        for a,b in self._links:
            if a in adjacency and b in adjacency:
                adjacency[a].add(b)
                adjacency[b].add(a)
        seen = set()
        out=[]
        for k in sorted(adjacency, key=self._order.get):
            if k in seen:
                continue
            stack=[k]
            seen.add(k)
            members=[]
            while stack:
                p=stack.pop()
                members.append(p)
                for n in sorted(adjacency[p]):
                    if n not in seen:
                        seen.add(n)
                        stack.append(n)
            out.append(sorted(members,key=self._order.get))
        return out

    def _state(self):
        return {"events":copy.deepcopy(self._events),"redirects":copy.deepcopy(self._redirects)}

    def _delta(self, before):
        old=before["events"]
        changed=sorted(k for k in set(old)|set(self._events) if old.get(k)!=self._events.get(k))
        old_red=before["redirects"]
        return {"events":changed, "redirects_added":{k:v for k,v in self._redirects.items() if old_red.get(k)!=v},
                "redirects_removed":{k:v for k,v in old_red.items() if self._redirects.get(k)!=v}}

    def _rebuild(self, now):
        groups=self._components()
        redirects={}
        specs={}
        for members in groups:
            anchor=members[0]
            eid=_event_id(anchor)
            for k in members[1:]:
                redirects[_event_id(k)] = eid
            specs[anchor]=members
        # Expose historical anchors as withdrawn rows, preserving ID and revision.
        for k in self._signals:
            if k not in specs:
                specs[k]=[]
        provisional={}
        for anchor,members in specs.items():
            eid=_event_id(anchor)
            refs=[_ref(k,self._signals[k]["revision"]) for k in members]
            refs.sort(key=lambda x:(x["source_id"],x["message_id"]))
            evs=sorted({e for k in members for e in self._signals[k]["evidence_refs"]})
            conflicts=[]
            for pair,kind in sorted(self._conflicts.items()):
                if set(pair).intersection(members):
                    conflicts.append({"kind":kind,"member_keys":[_ref(k,self._signals[k]["revision"]) for k in pair],"state":"open"})
            # Bounded fields: never silently truncate evidence/member sets.
            if len(conflicts)>40:
                raise ValueError("conflict capacity")
            score=[self._signals[k]["hype_score"] for k in members if self._signals[k]["hype_score"] is not None]
            v={"schema_version":"event.v1","event_id":eid,"anchor":dict(source_id=anchor[0],message_id=anchor[1]),
               "member_keys":refs,"evidence_refs":evs,"first_seen":self._first[anchor],"new_claim_refs":[],
               "conflicts":conflicts,"hype_score":max(score,default=None),"confidence_score":None,"news_value":None,
               "decision":"research" if members and (conflicts or set(members)&self._reviews) else "watch" if members else "skip",
               "server":copy.deepcopy(self._signals[anchor]["server"]),
               "state":"review" if members and (conflicts or set(members)&self._reviews) else "current" if members else "withdrawn",
               "publication_ready":False}
            old=self._events.get(eid)
            if old and all(old[x]==y for x,y in v.items()):
                provisional[eid]=old
            else:
                v["revision"]=old["revision"]+1 if old else 1
                v["last_changed"]=now
                provisional[eid]=v
        self._events=provisional
        self._redirects=redirects

    def propose(self,left,right,*,relationship,evidence_refs=(),verified=False,now,object_key=None):
        self._time(now)
        if relationship not in CANDIDATE or type(verified) is not bool:
            raise ValueError("invalid relationship")
        if object_key is not None and (relationship != "scoped_object" or not isinstance(object_key,str) or not SOURCE.fullmatch(object_key)):
            raise ValueError("late object_key only allowed for scoped_object")
        a,b=self._exact(left),self._exact(right)
        if a is None or b is None or a==b:
            return {"status":"rejected","reason":"source_revision"}
        l,r=self._signals[a], self._signals[b]
        if relationship not in EXACT or not verified:
            return {"status":"candidate","reason":"unverified_relationship"}
        refs=sorted(set(evidence_refs))
        if not refs or not set(refs).issubset(set(l["evidence_refs"])|set(r["evidence_refs"])):
            return {"status":"candidate","reason":"missing_current_relationship_evidence"}
        if l["server"] is None or r["server"] is None or l["server"]!=r["server"]:
            return {"status":"rejected","reason":"scope"}
        if l["published_at"] is None or r["published_at"] is None:
            return {"status":"candidate","reason":"unknown_time"}
        if abs(l["published_at"]-r["published_at"]) > MAX_GAP:
            return {"status":"rejected","reason":"time"}
        left_obj,right_obj=self._objects[a],self._objects[b]
        if left_obj and right_obj and left_obj!=right_obj:
            return {"status":"rejected","reason":"object"}
        if relationship=="scoped_object":
            if object_key is not None:
                if any(x is not None and x != object_key for x in (left_obj,right_obj)):
                    return {"status":"rejected","reason":"object"}
            elif not left_obj or left_obj!=right_obj:
                return {"status":"candidate","reason":"unknown_object"}
        # Complete component scope, time, object and capacity guards; no transitive drift.
        components=[g for g in self._components() if a in g or b in g]
        members={k for g in components for k in g}
        times=[self._signals[k]["published_at"] for k in members]
        objects={self._objects[k] for k in members if self._objects[k] is not None}
        if object_key is not None:
            objects.add(object_key)
        if max(times)-min(times)>MAX_GAP:
            return {"status":"rejected","reason":"time"}
        if len(objects)>1:
            return {"status":"rejected","reason":"object"}
        all_refs={e for k in members for e in self._signals[k]["evidence_refs"]}
        if len(members)>MAX_MEMBERS or len(all_refs)>MAX_EVIDENCE:
            return {"status":"candidate","reason":"capacity"}
        return {"status":"eligible","reason":"attested_exact_relationship"}

    def merge(self,left,right,*,relationship,evidence_refs=(),verified=False,now,object_key=None):
        self._time(now)
        result=self.propose(left,right,relationship=relationship,evidence_refs=evidence_refs,verified=verified,now=now,object_key=object_key)
        a,b=self._exact(left), self._exact(right)
        args={"left":copy.deepcopy(left),"right":copy.deepcopy(right),"relationship":relationship,
              "evidence_refs":sorted(set(evidence_refs)),"verified":verified}
        if object_key is not None:
            args["object_key"]=object_key
        if result["status"]!="eligible":
            # Conflict metadata only, not a merge and not on fuzzy/unproven links.
            if a and b and result["reason"] in ("scope","time","object"):
                pair=tuple(sorted((a,b)))
                if pair not in self._conflicts and sum(a in x for x in self._conflicts)<20 and sum(b in x for x in self._conflicts)<20:
                    before=self._state()
                    self._conflicts[pair]=result["reason"]
                    # Cap by current component conflict counts too.
                    if any(sum(bool(set(g)&set(p)) for p in self._conflicts)>40 for g in self._components()):
                        del self._conflicts[pair]
                    else:
                        self._rebuild(now)
                        result["changes"]=self._delta(before)
                        self._record("merge",args,now,result)
            return result
        pair=tuple(sorted((a,b)))
        if pair in self._links:
            if object_key is None or self._links[pair].get("object_key")==object_key:
                return {"status":"duplicate","event_id":self._owner(a)}
            # An accepted native link may be enriched by a later attested object link.
            # Preserve the old link in journal; replace only if this proof passed all guards.
        combined={k for g in self._components() if a in g or b in g for k in g}
        if sum(bool(combined&set(p)) for p in self._conflicts)>40:
            return {"status":"candidate","reason":"conflict_capacity"}
        before=self._state()
        self._links[pair]=args
        self._refresh_objects()
        self._rebuild(now)
        result={"status":"merged","event_id":self._owner(a),"changes":self._delta(before)}
        self._record("merge",args,now,result)
        return result

    def split(self,event_id,member_keys,*,now):
        """Remove all crossing links; exact revisions required; audit contains removed links."""
        self._time(now)
        chosen={self._exact(r) for r in member_keys}
        if None in chosen or not chosen:
            return {"status":"rejected","reason":"source_revision"}
        groups=[set(g) for g in self._components() if self._owner(g[0])==event_id]
        if not groups or not chosen < groups[0]:
            return {"status":"rejected","reason":"not_proper_subset"}
        before=self._state()
        cuts=[]
        for pair in sorted(self._links):
            if len(set(pair)&chosen)==1 and set(pair).issubset(groups[0]):
                cuts.append(self._links.pop(pair))
        self._reviews.update(groups[0])
        self._refresh_objects()
        self._rebuild(now)
        result={"status":"split","removed_links":cuts,"changes":self._delta(before)}
        self._record("split",{"event_id":event_id,"member_keys":sorted(member_keys,key=_canonical)},now,result)
        return result

    def dump(self):
        return _canonical({"version":self.VERSION,"journal":self._journal})

    @classmethod
    def load(cls, data):
        d=json.loads(data)
        if set(d)!={"version","journal"} or d["version"]!=cls.VERSION or not isinstance(d["journal"],list):
            raise ValueError("invalid journal")
        store=cls()
        for entry in d["journal"]:
            if entry["op"] not in ("ingest","merge","split"):
                raise ValueError("invalid operation")
            result=getattr(store,entry["op"])(**entry["args"],now=entry["now"])
            if result!=entry["result"]:
                raise ValueError("journal mismatch")
        if store.dump()!=_canonical(d):
            raise ValueError("journal replay mismatch")
        return store
