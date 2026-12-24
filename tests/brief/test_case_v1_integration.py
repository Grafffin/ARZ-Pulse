import copy, json, tempfile, unittest
from pathlib import Path
from cases.brief import assemble_case, validate_packet
from cases.brief.demo import build_demo, demo_inputs
from cases.brief.render import case_card_html
from cases.brief.store import CaseStore
from cases.context import extract_context
from cases.decisions import extract_decisions

class IntegrationTests(unittest.TestCase):
    def test_verified_correction_and_context(self):
        p,t=build_demo(); self.assertEqual(p['decision']['state'],'draft')
        c={x['value'].get('outcome'):x for x in p['claims'] if x['predicate']=='decision'}
        self.assertEqual(c['upheld']['state'],'superseded');self.assertEqual(c['revoked']['state'],'verified');self.assertIn(c['upheld']['id'],c['revoked']['supersedes'])
        self.assertEqual({x['predicate'] for x in p['claims'] if x['predicate'].startswith('asset_')},{'asset_relation','asset_valuation'})
        self.assertFalse(p['publication_ready']);self.assertIsNone(p['scores']['hype'])
    def test_unverified_is_research(self):
        p,t=build_demo(attested=False);self.assertEqual(p['decision']['state'],'research');self.assertTrue(any(x['state']=='unresolved' for x in p['conflicts']));self.assertFalse(any(x['state']=='verified' for x in p['claims'] if x['predicate'] in ('decision','sanction')))
    def test_idempotent_and_reordered(self):
        a,d,c,t=demo_inputs();first=assemble_case(metadata=a,parts=[extract_decisions(d),extract_context(c)],current_tokens=t)
        d['posts'].reverse();c['observations'].reverse();c['evidence'].reverse()
        second=assemble_case(metadata=a,parts=[extract_context(c),extract_decisions(d)],current_tokens=t)
        self.assertEqual(first,second);self.assertEqual(first,build_demo()[0])
    def test_revision_store_and_authority_withdrawal(self):
        p,t=build_demo();a,d,c,_=demo_inputs()
        with tempfile.TemporaryDirectory() as temp:
            store=CaseStore(Path(temp)/'case.sqlite');one=store.put(p,t);two=store.put(p,t);self.assertEqual(one,two)
            stale=dict(t);stale.pop('fixture:revisit1_authority')
            with self.assertRaises(ValueError):store.read_current(p['case_id'],stale)
            q=assemble_case(metadata=a,parts=[extract_decisions(d),extract_context(c)],current_tokens=stale)
            self.assertNotEqual(q['input_digest'],p['input_digest']);self.assertFalse(any(x['state']=='verified' and x['value'].get('outcome')=='revoked' for x in q['claims']))
            update=store.put(q,stale);self.assertEqual(update['case_id'],p['case_id']);self.assertEqual(update['revision'],2);self.assertEqual(store.read_current(p['case_id'],stale),update)
    def test_stale_trigger_blocks_draft(self):
        p,t=build_demo();a,d,c,_=demo_inputs();stale=dict(t);stale.pop('fixture:original')
        q=assemble_case(metadata=a,parts=[extract_decisions(d),extract_context(c)],current_tokens=stale);self.assertNotEqual(q['decision']['state'],'draft')
    def test_render_has_labels_not_html_injection(self):
        p,t=build_demo();p['missing'].append(dict(field='<script>alert(1)</script>',reason='not_observed',evidence_refs=[]));h=case_card_html(p,t)
        self.assertIn('Синтетический стенд',h);self.assertIn('Хронология',h);self.assertIn('&lt;script&gt;',h);self.assertNotIn('<script>',h)
    def test_no_live_or_wrong_refs(self):
        a,d,c,t=demo_inputs();a['mode']='live'
        with self.assertRaises(ValueError):assemble_case(metadata=a,parts=[],current_tokens=t)
        p,t=build_demo();p['claims'][0]['evidence_refs']=['evd:faked1']
        with self.assertRaises(ValueError):validate_packet(p,t)
    def test_actual_integrated_examples_pass_independent_qa(self):
        import sys
        root=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(root/'tests/cases'))
        try:
            from check_case_v1_quality import validate_packet as independent_qa
            schema=json.loads((root/'contracts/case_v1.schema.json').read_text())
            for a in (True,False):self.assertEqual(independent_qa(build_demo(attested=a)[0],schema),[])
        finally:sys.path.pop(0)

if __name__=='__main__':unittest.main()
