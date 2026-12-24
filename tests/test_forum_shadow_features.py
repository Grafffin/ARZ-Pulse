import importlib.util,pathlib,sys
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic
spec=importlib.util.spec_from_file_location('forum_features',pathlib.Path('research/model-eval/forum_shadow_features.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
a=m.candidate('Здравствуйте. В жалобе отказано.','В жалобе отказано.')
assert a and m.validate_payload(a)
assert m.validate_suggestion(a,dict(label='rejected',refs=['C1']))['authority_verified'] is False
assert not m.validate_suggestion(a,dict(label='accepted',refs=['C1']))
assert not m.validate_suggestion(a,dict(label='rejected',refs=['C99']))
assert not m.validate_suggestion(a,dict(label='rejected',refs=['C1'],author='invented'))
assert not m.candidate('Жалоба принята.','Жалоба отклонена.')
assert m.candidate('Жалоба принята?','Жалоба принята?')
assert not m.validate_suggestion(m.candidate('Жалоба принята?','Жалоба принята?'),dict(label='accepted',refs=['C1']))
for raw in ['Жалоба принята Никнейм_Игрок','Жалоба принята https://example.com','Жалоба принята @handle','Жалоба принята 123456789','Жалоба принята телефон']:
 assert m.normalize(raw) is None,raw
c=m.normalize('Если жалоба принята, то сообщим.')
assert c and not m.validate_suggestion(c,dict(label='accepted',refs=['C1']))
assert not m.validate_suggestion(dict(clauses=[dict(ref='C1',tokens=['PRIVATE_NAME_FIXTURE'])]),dict(label='accepted',refs=['C1']))
eligible=[];guarded=[]
for k,t,gold in semantic.FORUM_BENCH_CASES:
 p=m.normalize(t)
 if p and m.validate_payload(p):
  eligible.append(k)
  if m.validate_suggestion(p,dict(label=gold,refs=[r['ref'] for r in p['clauses']])):guarded.append(k)
print('Normalized gold usable:',len(eligible),'of 18;',eligible,'gold label passes safety validation:',len(guarded),guarded)
print('PASS finite realm vocabulary, no identity tokens, dual-source exact, rejection of unsafe claims, references; offline only')
