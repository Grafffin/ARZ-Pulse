import pathlib,unittest
from ops import replay_forum_v8_matched as m
from unittest.mock import patch
class Matched(unittest.TestCase):
 def test_exact_pair(self):
  compare,visible,closed=m.module(pathlib.Path('app.py'));raw='Здравствуйте, ваша жалоба принята, ознакомьтесь с ответом.';html='<p>'+raw+'</p>';vis,_=visible(html,max_visible=64000)
  row=('12','34',1,'2026-12-24T23:00:00+00:00','a'*64,m.sha(raw),m.sha(vis),'Drake · Жалоба: заявление, не доказанный факт · Закрыта',0)
  data=dict(id=34,thread=dict(id=12,is_closed=True),url='https://forum.arizona-rp.com/threads/12/post-34',create_date=m.stamp(row[3]),text_content=raw,html_content=html)
  r,s=m.evaluate(row,dict(status='success',data=data),compare,visible)
  self.assertEqual(r,'paired');self.assertTrue(s['v8_only_disposition'])
  for changes,expect in [(dict(text_content='Жалоба отклонена.'),'content_changed'),(dict(html_content=''),'representation_missing'),(dict(id=35),'identity'),(dict(thread=dict(id=12,is_closed=False)),'state_changed'),(dict(create_date=m.stamp(row[3])+1),'date_changed')]:
   self.assertEqual(m.evaluate(row,dict(status='success',data=dict(data,**changes)),compare,visible)[0],expect)
 def test_http_guard(self):
  self.assertEqual(m.get('https://unexpected', 'not-used'),('identity',None))
  with patch.object(m.urllib.request,'build_opener',side_effect=OSError()):
   self.assertEqual(m.get('12','not-used'),('network_or_schema',None))
if __name__=='__main__':unittest.main()
