import unittest
import youtube_metadata as y

class TestYoutube(unittest.TestCase):
    channel="UCXotYezBideUT6nfBryO1uw"
    ids=["Abcdef12345","Xbcdef12345"]
    def collect(self,owner=None,privacy="public",empty=False):
        calls=[]
        def get(method,params,key):
            calls.append(method)
            self.assertNotIn("key",params)
            if method=="channels":return [{"id":self.channel,"contentDetails":{"relatedPlaylists":{"uploads":"UU"+self.channel[2:]}}}]
            if method=="playlistItems":return [] if empty else [{"contentDetails":{"videoId":x}} for x in self.ids+self.ids[:1]]
            self.assertEqual(params["id"],",".join(self.ids))
            return [{"id":x,"snippet":{"channelId":owner or self.channel,"title":"Привет","publishedAt":"2026-12-23T12:00:00Z"},
                     "status":{"privacyStatus":privacy if i else "public"}} for i,x in enumerate(self.ids)]
        return y.collect(self.channel,"fixture",get),calls
    def test_requests(self):
        r,calls=self.collect();self.assertEqual(r["requests"],3);self.assertEqual(len(r["items"]),2)
        self.assertEqual(calls,["channels","playlistItems","videos"])
    def test_private(self):self.assertEqual(len(self.collect(privacy="private")[0]["items"]),1)
    def test_wrong_owner(self):
        with self.assertRaises(y.ApiError):self.collect(owner="UC"+"z"*22)
    def test_empty(self):
        r,c=self.collect(empty=True);self.assertEqual(r["requests"],2);self.assertEqual(r["items"],[])
    def test_invalid_key(self):
        with self.assertRaises(ValueError):y.request("channels",{},"")
        with self.assertRaises(ValueError):y.request("evil",{},"A"*40)
    def test_invalid_channel(self):
        with self.assertRaises(ValueError):y.collect("https://evil", "",lambda *a: self.fail())
if __name__=="__main__":unittest.main()
