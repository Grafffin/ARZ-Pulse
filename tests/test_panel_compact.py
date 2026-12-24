import unittest
from collections import defaultdict

import panel_ui as ui


class CompactPanel(unittest.TestCase):
    hidden = '<input type=hidden name=csrf value=token>'

    def check_markup(self, html):
        for tag in ('details', 'summary', 'form', 'section', 'article'):
            self.assertEqual(html.count('<'+tag), html.count('</'+tag+'>'), tag)
        self.assertNotIn('<script>', html)

    def test_nav_and_sources(self):
        nav = ui.header('editorial', 10, 1, 16, 50, 1, True, {'state':'normal'})
        self.assertIn('/editorial-desk', nav)
        self.assertEqual(nav.count('aria-current="page"'), 1)
        for sources in ([], [('example','Опрос OK',1,22)]):
            html = ui.source_table(sources, [], {}, set(), {}, self.hidden, {}, {})
            self.check_markup(html)
            self.assertIn('Показано '+str(len(sources)), html)

    def test_queue(self):
        rows = [('forum:1','complaint','<script>','Drake','reply_available',2,1,
                 '[]','review','hi',1,False,82,1,0,[],'ready')]
        filters = dict(q='', kind='all', state='all', sort='priority', fresh='all')
        html = ui.editorial_table(rows,1,1,filters,self.hidden,desk={})
        self.check_markup(html)
        self.assertIn(self.hidden, html)
        self.assertIn('/editorial-brief?', html)

    def test_selection(self):
        row = dict(title='<script>',kind='complaint',reason='x',interest=80,
                   href='/editorial-brief?id=forum%3A1&revision=1')
        for research in ([], [row]):
            html = ui.editorial_newsdesk_html(dict(primary=[], research=research,
                official_history=[], legacy_ready=0, legacy_gate_reasons={}))
            self.check_markup(html)
            self.assertIn('id="research"', html)
            if research:
                self.assertIn('&lt;script&gt;', html)

    def test_brief(self):
        brief = defaultdict(str,event_id='forum:1',revision=1,kind='complaint',
            headline_as_source_label='<script>',source_count=0,source_records=[],
            truncated_sources=False,server_labels_not_verified='Drake',
            verification='reply_available')
        html = ui.editorial_brief_html(brief)
        self.check_markup(html)
        for anchor in ('checklist','evidence'):
            self.assertIn('#'+anchor,html)
            self.assertIn('id='+anchor,html)


if __name__ == '__main__':
    unittest.main()
