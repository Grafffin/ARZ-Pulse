"""J01–J04: exact already observed video pointers, optional authorized fixture episode."""
import re
from events.relations import editorial_relation
from cases.brief.dependencies import digest
EPISODE={"mode","video_ref","source_url","start_ms","end_ms","duration_ms","content_token","role","role_ref","authorized","digest"}

def video_pointer(source,target,observation,*,now,episode=None):
    relation=editorial_relation(source,target,observation,now=now)
    out=dict(state="candidate" if relation["status"]=="linked" else relation["status"],reason=relation["reason"],relation=relation["relation"],content_verified=False,speaker_role=None,episode=None,independent_confirmation=False,publication_ready=False)
    if relation["status"]!="linked" or not relation["relation"] or relation["relation"]["kind"]!="cites" or source["platform"]!="youtube":return out
    out["state"]="pointer_only"
    if episode is None:return out
    if not isinstance(episode,dict) or set(episode)!=EPISODE or episode["mode"]!="synthetic" or episode["authorized"] is not True or episode["digest"]!=digest({k:v for k,v in episode.items() if k!="digest"}):
        out["reason"]="episode_not_authorized_or_unbound";return out
    if episode["video_ref"]!=observation["source"] or episode["source_url"]!=source["url"] or not all(type(episode[k]) is int for k in ("start_ms","end_ms","duration_ms")) or not 0<=episode["start_ms"]<episode["end_ms"]<=episode["duration_ms"] or not isinstance(episode["content_token"],str) or not re.fullmatch(r"[a-f0-9]{64}",episode["content_token"]):
        out["reason"]="episode_revision_or_range";return out
    out["episode"]=dict(start_ms=episode["start_ms"],end_ms=episode["end_ms"],content_token=episode["content_token"],fixture_only=True)
    # A content selection is not evidence that the speaker has authority.
    if episode["role"] in ("commentator","official_speaker","participant") and episode["role_ref"] in source["signal"]["evidence_refs"]:
        out["speaker_role"]=dict(label=episode["role"],ref=episode["role_ref"],authority_verified=False)
    out["state"]="fixture_episode_pointer";return out
