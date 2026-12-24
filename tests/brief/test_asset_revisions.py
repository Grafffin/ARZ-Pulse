import copy
import unittest

from cases.brief import assemble_case, validate_packet
from cases.brief.demo import demo_inputs
from cases.brief.render import case_card_html
from cases.context import extract_context
from cases.decisions import extract_decisions


class AssetRevisions(unittest.TestCase):
    def setUp(self):
        self.meta, decisions, context, self.tokens = demo_inputs()
        self.parts = [extract_decisions(decisions), extract_context(context)]

    def build(self, tokens):
        return assemble_case(metadata=self.meta, parts=self.parts, current_tokens=tokens)

    def test_partial_withdrawal(self):
        original = self.build(self.tokens)
        for key in ('identity', 'owned001', 'owned001_authority', 'valuation001',
                    'valuation001_authority'):
            with self.subTest(key=key):
                tokens = self.tokens.copy()
                del tokens['fixture:' + key]
                result = self.build(tokens)
                self.assertEqual(original['case_id'], result['case_id'])
                self.assertNotEqual(original['input_digest'], result['input_digest'])
                self.assertFalse(result['publication_ready'])
                self.assertTrue(any(x['predicate']=='decision' and x['state']=='verified'
                                    for x in result['claims']))
                self.assertIn('assets.valuation', [m['field'] for m in result['missing']])
                self.assertNotIn('10000–20000', case_card_html(result, tokens))
                price = next(x for x in result['claims'] if x['predicate']=='asset_valuation')
                self.assertEqual(price['state'], 'withdrawn')
                price['state'] = 'reported'
                if key.startswith('owned'):
                    with self.assertRaisesRegex(ValueError, 'valuation_without_ownership'):
                        validate_packet(result, tokens)
        self.assertEqual(original, self.build(self.tokens))

    def test_unrelated_or_expired_ownership_rejected(self):
        for field in ('relation', 'asset_game_id', 'valid_to'):
            with self.subTest(field=field):
                parts = copy.deepcopy(self.parts)
                owner = next(x for x in parts[1]['claims'] if x['predicate']=='asset_relation')
                if field == 'valid_to':
                    owner[field]['utc'] = self.meta['as_of'] - 1
                else:
                    owner['value'][field] = 'rented' if field == 'relation' else 'other'
                with self.assertRaisesRegex(ValueError, 'valuation_without_ownership'):
                    assemble_case(metadata=self.meta, parts=parts, current_tokens=self.tokens)
