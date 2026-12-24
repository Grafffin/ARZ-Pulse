"""P32 directional evidence pointers and explicit episode relationships.

No independent confirmation from a link; even a correction is a reported
relation until the substantive evidence is reviewed. Synthetic only.
"""
from __future__ import annotations
from copy import deepcopy
from .source_links import verify_source_link
from cases.brief.dependencies import digest

TYPES={"cites","continues","corrects","confirms"}
PROOF_FIELDS={"kind","source_ref","target_ref","source_episode","target_episode","explicit_link","evidence_ref","mode","digest"}

def editorial_relation(source,target,observation,*,now,proof=None):
    base=verify_source_link(source,target,observation,now=now)
    out=dict(status=base["status"],reason=base["reason"],relation=None,merge_args=None,
             independent_confirmation=False,claim_verified=False,publication_ready=False)
    if base["status"] not in ("eligible","linked"):return out
    relation=dict(kind="cites" if base["status"]=="linked" else "reply_pointer",
                  source=deepcopy(observation["source"]),target=deepcopy(observation["target"]),
                  evidence_ref=observation["evidence_ref"],checked_at=observation["checked_at"])
    if proof is not None:
        if not isinstance(proof,dict) or set(proof)!=PROOF_FIELDS or proof["mode"]!="synthetic" or proof["digest"]!=digest({k:v for k,v in proof.items() if k!="digest"}):
            return dict(out,status="blocked",reason="invalid_episode_proof")
        if proof["kind"] not in TYPES or proof["source_ref"]!=relation["source"] or proof["target_ref"]!=relation["target"] or proof["explicit_link"]!=target["url"] or proof["evidence_ref"]!=relation["evidence_ref"]:
            return dict(out,status="blocked",reason="episode_proof_mismatch")
        if not isinstance(proof["source_episode"],str) or not proof["source_episode"] or proof["source_episode"]!=proof["target_episode"]:
            return dict(out,status="candidate",reason="different_or_unknown_episode",relation=relation)
        if proof["kind"]!="cites":
            if source["platform"]=="youtube":return dict(out,status="candidate",reason="video_content_not_verified",relation=relation)
            if source["signal"]["published_at"]<target["signal"]["published_at"]:return dict(out,status="blocked",reason="reverse_temporal_relation")
            relation["kind"]=proof["kind"];relation["episode"]=proof["source_episode"]
        # A same-channel reply with explicit same-episode proof can represent
        # continuation. Corrections/confirmations remain directed relations.
        if relation["kind"]=="continues" and base["status"]=="eligible":out["merge_args"]=base["merge_args"]
    out.update(status="linked",relation=relation,reason="directional_relation_only" if out["merge_args"] is None else "exact_episode_continuation")
    return out


class RelationLedger:
    def __init__(self):self._edges={};self._history=[]
    def add(self,result):
        if result.get("status")!="linked" or not result.get("relation") or result.get("claim_verified") is not False:return False
        r=deepcopy(result["relation"]);key=digest(r)
        if key in self._edges:return False
        self._edges[key]=r;self._history.append(dict(action="add",key=key));return True
    def invalidate(self,source_id,message_id,revision):
        doomed=[k for k,r in self._edges.items() if any(q["source_id"]==source_id and q["message_id"]==message_id and q["revision"]!=revision for q in (r["source"],r["target"]))]
        for k in doomed:del self._edges[k];self._history.append(dict(action="invalidate",key=k))
        return len(doomed)
    def remove(self,key):
        if key not in self._edges:return False
        del self._edges[key];self._history.append(dict(action="remove",key=key));return True
    def edges(self):return deepcopy(self._edges)
    def history(self):return deepcopy(self._history)
