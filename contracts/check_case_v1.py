"""Offline K0 structural checks; not a semantic/evidence validator."""
import copy
import json
from pathlib import Path

import jsonschema

root = Path(__file__).resolve().parent
schema = json.loads((root / 'case_v1.schema.json').read_text(encoding='utf-8'))
example = json.loads((root / 'case_v1.synthetic.json').read_text(encoding='utf-8'))
jsonschema.Draft202012Validator.check_schema(schema)
validator = jsonschema.Draft202012Validator(schema)
validator.validate(example)
for label, mutate in [
    ('publication', lambda x: x.update(publication_ready=True)),
    ('unknown field', lambda x: x['character_ref'].update(real_name='not allowed')),
    ('bad typed value', lambda x: x['claims'][0]['value'].update(duration_unit='years')),
    ('negative score', lambda x: x['scores'].update(hype=-1)),
    ('no evidence', lambda x: x['claims'][0].update(evidence_refs=[])),
    ('fixture as live', lambda x: x.update(mode='live')),
    ('unknown time with false precision', lambda x: x['claims'][0]['valid_to'].update(precision='second')),
    ('unattested authority', lambda x: x['evidence'][0].update(authority='attested_at_event')),
    ('unresolved identity with stable ID', lambda x: x['character_ref'].update(game_id='fictional-id')),
]:
    modified = copy.deepcopy(example)
    mutate(modified)
    assert not validator.is_valid(modified), label
print('PASS CaseV1 schema and synthetic example; all 9 structural negative cases rejected. K4 semantic validation required.')
