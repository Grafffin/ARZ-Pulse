import ast,html.parser,datetime,re,pathlib,urllib.parse
from panel_ui import external_table
tree=ast.parse(pathlib.Path('app.py').read_text())
f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='external_parse_arzhub')
env=dict(globals());exec(compile(ast.Module(body=[f],type_ignores=[]),'app.py','exec'),env)
parse=env['external_parse_arzhub']
raw=b'<div><h2><a href="https://arzhub.top/items/changes/2026-12-23">date</a></h2><span class="text-sm text-neutral-400">'+ '15 новых предметов, 4 правки статов и свойств, 17 правок описаний'.encode()+b'</span></div>'
rows=parse(raw)
assert len(rows)==1 and 'Новые: 15' in rows[0][1] and 'Статы/свойства: 4' in rows[0][1] and 'Описания: 17' in rows[0][1]
for r in [raw.replace(b'arzhub.top',b'evil.example'),raw.replace(b'2026-12-23',b'2026-02-31'),b'<html>Access denied</html>']:
 try:parse(r);assert False
 except ValueError:pass
print('PASS valid date, exact host, normalized counts and invalid listing')
p=pathlib.Path('arzhub-fixture.html')
if p.exists():
 rows=parse(p.read_bytes());print('REAL sample',len(rows),rows[0][1]);assert len(rows)>=7 and rows[0][0]=='2026-12-23'
ui=external_table([('arzhub.changes','ArzHub','https://arzhub.top/items/changes',1,'OK',0,0,7)],
 [(r[1],r[2],100,100,1,1,r[3],r[4]) for r in rows],'')
assert 'https://arzhub.top/items/changes/2026-12-23' in ui and 'неофициальная' in ui
print('PASS canonical links and secondary-source caveat')
