import unittest

from quality.complaint_desk import _lead, ACTIONS
from quality.lead_view import render


class LeadView(unittest.TestCase):
    def setUp(self):
        url = 'https://forum.arizona-rp.com/threads/12/'
        rows = []
        for i, role in enumerate(('original_statement', 'reply_statement'), 1):
            rows.append(dict(role=role, url=url+'post-'+str(i), date='2026-12-23T12:00:00+04:00',
                             date_kind='source_post_date', source_token=str(i)*64, observed_at=1798104600,
                             representation='both', facts=[], reply_diagnostics=dict(crosscheck='same',comparison='same_label')))
        rows[0]['facts'] = [dict(kind='penalty_duration_mentioned',value='ban:30:days'),
                            dict(kind='rule_reference_mentioned',value='3.1')]
        rows[1]['facts'] = [dict(kind='administrative_statement_mentioned',value='penalty_removed')]
        self.card = _lead(dict(links=[dict(url=url)],case_revision=1,observations=rows,
                               publication_ready=False,source_gate='reply_available',truncated=False),1798104639)

    def test_lead_view(self):
        body = render(self.card)
        for text in ('блокировка на 30 дн.', 'Пункт правил 3.1', 'наказание сняли', 'не подтверждены',
                     '23.12.2026 08:00 UTC', 'ЧСП', 'имуществе', ACTIONS['authority'], 'post-1','post-2'):
            self.assertIn(text,body)
        self.assertNotIn('1'*64,body)

    def test_empty(self):
        self.card.update(timeline=[],next_check='original')
        self.assertIn(ACTIONS['original'],render(self.card))

    def test_no_arbitrary_text_or_links(self):
        self.card['action']='<script>'
        self.card['timeline'][0]['mentions'][0]['value']='<script>'
        self.assertNotIn('<script>',render(self.card))
        for url in ('javascript:alert(1)','https://forum.arizona-rp.com/threads/13/post-1'):
            self.card['timeline'][0]['url']=url
            with self.assertRaises(ValueError):
                render(self.card)


if __name__ == '__main__':
    unittest.main()
