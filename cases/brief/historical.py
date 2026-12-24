"""P18 provenance gate, separate from CaseV1 synthetic and current adapters.

No retrieval, no write, no promotion to current facts. A registry must be
pinned by a trusted operator outside the submitted observation. There is no
approved historical registry bundled with the application.
"""
from __future__ import annotations

import re
from .dependencies import digest

HEX=re.compile(r"[0-9a-f]{64}")
LOCATOR=re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/post-([1-9][0-9]{0,19})")
FIELDS={"source_url","event_id","source_token","captured_at","revision","archive_sha256","origin"}
ENTRY=FIELDS|{"allowed_use","attestation_ref"}


def historical_reference(observation, *, registry=None, trusted_registry_sha256=None):
    """Return a historical pointer, never a current fact or verified sanction.

    Registry pin must originate in independently approved local configuration,
    not in the archive or request. No path receives this from HTTP/model input.
    """
    if not isinstance(trusted_registry_sha256,str) or not HEX.fullmatch(trusted_registry_sha256):
        raise ValueError("historical_registry_not_approved")
    if not isinstance(registry,list) or not 1<=len(registry)<=1000 or digest(registry)!=trusted_registry_sha256:
        raise ValueError("historical_registry_mismatch")
    if not isinstance(observation,dict) or set(observation)!=FIELDS:
        raise ValueError("historical_observation_shape")
    url=observation["source_url"]
    m=LOCATOR.fullmatch(url) if isinstance(url,str) else None
    if not m or observation["event_id"]!="forum:"+m[1] or observation["origin"]!="retained_public_observation":
        raise ValueError("historical_scope_or_origin")
    if not all(isinstance(observation[k],str) and HEX.fullmatch(observation[k]) for k in ("source_token","archive_sha256")):
        raise ValueError("historical_reference_token")
    if type(observation["revision"]) is not int or observation["revision"]<1 or type(observation["captured_at"]) is not int or not 946684800<=observation["captured_at"]<4102444800:
        raise ValueError("historical_reference_time")
    matched=[row for row in registry if isinstance(row,dict) and set(row)==ENTRY and
             all(row[k]==observation[k] for k in FIELDS)]
    if len(matched)!=1 or matched[0]["allowed_use"]!="historical_case_reference_only":
        raise ValueError("historical_entry_not_attested")
    ref=matched[0]["attestation_ref"]
    if not isinstance(ref,str) or not HEX.fullmatch(ref):
        raise ValueError("historical_attestation_invalid")
    return dict(schema="historical_reference.v1",**observation,attestation_ref=ref,
                state="historical_only",current=False,authority_verified=False,
                publication_ready=False,model_used=False)
