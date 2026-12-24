import copy
import unittest
from events.source_links import verify_source_link

NOW=1_000_000
def record(platform,source_id,message_id,url,*,scope="scope.a",server="drake",world="pc",pub=999_000,rev=1,origin=None):
    return {"signal":{"schema_version":"signal.v1","source_id":source_id,"message_id":message_id,
            "revision":rev,"status":"active","server":{"world":world,"key":server},
            "published_at":pub,"observed_at":999_900,"origin_group":origin,
            "evidence_refs":["evd:synth"+message_id.lower().replace("-","_")],"hype_score":None,
            "modality":"reference","text_hash":None},"platform":platform,"url":url,
            "source_scope":scope,"enabled":True,"public":True,"current":True}

def ref(r):
    return {k:r["signal"][k] for k in ("source_id","message_id","revision")}

def observation(source,target,kind):
    return {"kind":kind,"source":ref(source),"target":ref(target),"source_url":source["url"],
            "citation_url":target["url"],"evidence_ref":source["signal"]["evidence_refs"][0],
            "checked_at":999_950,"verifier_state":"verified_current","source_scope":source["source_scope"],
            "target_scope":target["source_scope"]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.yt=record("youtube","yt.synthetic","abcdefghijk","https://www.youtube.com/watch?v=abcdefghijk")
        self.f=record("forum","forum.synthetic","101","https://forum.arizona-rp.com/threads/101/",scope="scope.b")
        self.p=record("forum","forum.synthetic","102","https://forum.arizona-rp.com/threads/101/post-102",scope="scope.b")
        self.tg1=record("telegram","tg.synthetic","15","https://t.me/synthetic_channel/15")
        self.tg2=record("telegram","tg.synthetic","16","https://t.me/synthetic_channel/16")

    def check(self,a,b,kind,expected,reason=None,**updates):
        o=observation(a,b,kind)
        o.update(updates)
        r=verify_source_link(a,b,o,now=NOW)
        self.assertEqual(r["status"],expected,r)
        if reason:self.assertEqual(r["reason"],reason,r)
        self.assertFalse(r["independent_confirmation"])
        self.assertFalse(r["claim_verified"])
        self.assertFalse(r["publication_ready"])
        self.assertEqual(r["merge_args"] is not None,expected=="eligible")
        return r

    def test_exact_forum(self):
        self.check(self.yt,self.f,"youtube_forum_citation","eligible")
        r=self.check(self.yt,self.p,"youtube_forum_citation","eligible")
        self.assertEqual(r["merge_args"]["relationship"],"native_link")
        self.assertEqual(r["merge_args"]["left"],ref(self.yt))

    def test_exact_tg_reply(self):
        r=self.check(self.tg2,self.tg1,"telegram_direct_reply","eligible")
        self.assertEqual(r["merge_args"]["relationship"],"native_reply")
        self.check(self.tg1,self.tg2,"telegram_direct_reply","blocked","invalid_reply_direction")

    def test_telegram_forum(self):
        self.check(self.tg2,self.p,"telegram_forum_citation","eligible")

    def test_official_citations(self):
        official=record("official_help","help.synthetic","123456","https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-example")
        self.check(self.yt,official,"youtube_official_citation","eligible")
        official=record("telegram","tg.synthetic","15","https://t.me/arizona_rpcom/15")
        self.check(self.yt,official,"youtube_official_citation","eligible")
        self.check(self.yt,self.tg1,"youtube_official_citation","blocked","invalid_platform_pair")

    def test_no_fuzzy_or_manual_merge(self):
        for kind in ("same_nickname","similar_text","possible_link"):
            self.check(self.yt,self.f,kind,"candidate","heuristic_not_proof")
        self.check(self.tg1,self.f,"editorial_tg_pointer","candidate","manual_editorial_pointer")
        self.check(self.yt,self.f,"youtube_forum_citation","candidate","verifier_not_current",verifier_state="possible")

    def test_source_and_target_revision_guards(self):
        ob=observation(self.yt,self.f,"youtube_forum_citation")
        for record_ in (self.yt,self.f):
            record_["signal"]["revision"]=2
            r=verify_source_link(self.yt,self.f,ob,now=NOW)
            self.assertEqual(r["reason"],"revision_mismatch")
            record_["signal"]["revision"]=1

    def test_enabled_public_current(self):
        for field,reason in (("enabled","disabled_source"),("public","not_public"),("current","not_current")):
            self.f[field]=False
            self.check(self.yt,self.f,"youtube_forum_citation","blocked",reason)
            self.f[field]=True
        self.f["signal"]["status"]="deleted"
        self.f["signal"]["evidence_refs"]=[]
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","not_current")

    def test_missing_source_ref_target_evidence_not_enough(self):
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","missing_source_citation_evidence",evidence_ref=self.f["signal"]["evidence_refs"][0])

    def test_scope_mismatch(self):
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","source_scope_mismatch",target_scope="scope.c")
        self.f["signal"]["server"]["key"]="phoenix"
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","server_mismatch")
        self.f["signal"]["server"]["key"]="drake"
        self.f["signal"]["server"]["world"]="mobile"
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","server_mismatch")
        self.f["signal"]["server"]=None
        self.check(self.yt,self.f,"youtube_forum_citation","candidate","unknown_server")

    def test_time_guards(self):
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","invalid_observation_time",checked_at=NOW+1)
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","invalid_observation_time",checked_at=999_899)
        self.f["signal"]["published_at"]=None
        self.check(self.yt,self.f,"youtube_forum_citation","candidate","unknown_publication_time")
        self.f["signal"]["published_at"]=1
        self.yt["signal"]["published_at"]=3_000_000
        self.yt["signal"]["observed_at"]=3_000_000
        o=observation(self.yt,self.f,"youtube_forum_citation")
        o["checked_at"]=3_000_001
        self.assertEqual(verify_source_link(self.yt,self.f,o,now=3_000_001)["reason"],"outside_event_window")

    def test_expired_relation(self):
        ob=observation(self.yt,self.f,"youtube_forum_citation")
        self.assertEqual(verify_source_link(self.yt,self.f,ob,now=NOW+29*86400)["reason"],"stale_relation")

    def test_cross_channel_reply(self):
        self.tg1["source_scope"]="scope.b"
        self.check(self.tg2,self.tg1,"telegram_direct_reply","blocked","cross_channel_reply")
        self.tg1["source_scope"]="scope.a"
        self.tg1["url"]="https://t.me/synthetic_other/15"
        self.check(self.tg2,self.tg1,"telegram_direct_reply","blocked","cross_channel_reply")

    def test_exact_url_and_post_only(self):
        self.check(self.yt,self.p,"youtube_forum_citation","candidate","target_url_not_exact",citation_url=self.f["url"])
        self.check(self.yt,self.p,"youtube_forum_citation","blocked","source_url_mismatch",source_url="https://www.youtube.com/watch?v=abcdefghijz")
        self.p["url"]="https://forum.arizona-rp.com/posts/102/"
        self.check(self.yt,self.p,"youtube_forum_citation","candidate","post_thread_unbound")

    def test_trick_urls(self):
        for url in ("http://forum.arizona-rp.com/threads/101/","https://forum.arizona-rp.com.evil.test/threads/101/",
                    "https://forum.arizona-rp.com/threads/101/?x=1","https://forum.arizona-rp.com/threads/101/#post-102",
                    "https://forum.arizona-rp.com/threads/0101/","https://user@forum.arizona-rp.com/threads/101/"):
            self.f["url"]=url
            self.check(self.yt,self.f,"youtube_forum_citation","blocked","invalid_record")
    def test_repost_and_same_origin_only_reach(self):
        r=self.check(self.yt,self.f,"repost","candidate","repost_reach_only")
        self.assertTrue(r["reach_only"])
        self.yt["signal"]["origin_group"]=self.f["signal"]["origin_group"]="origin.synthetic"
        r=self.check(self.yt,self.f,"youtube_forum_citation","eligible")
        self.assertTrue(r["reach_only"])

    def test_inputs_read_only(self):
        before=copy.deepcopy((self.yt,self.f))
        result=self.check(self.yt,self.f,"youtube_forum_citation","eligible")
        result["merge_args"]["left"]["revision"]=9
        self.assertEqual((self.yt,self.f),before)

    def test_invalid_shape_and_identity(self):
        self.f["signal"]["message_id"]="wrong"
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","invalid_record")
        self.f["signal"]["message_id"]="101"
        self.check(self.yt,self.f,"youtube_forum_citation","blocked","invalid_observation", extra="must reject")

    def test_self_link(self):
        self.check(self.yt,self.yt,"youtube_forum_citation","blocked","self_reference")

if __name__=="__main__":unittest.main()
