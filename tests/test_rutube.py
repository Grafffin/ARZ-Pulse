import ast,json,pathlib,re,sqlite3,tempfile,types,datetime,urllib.parse,html.parser
from panel_ui import external_table
tree=ast.parse(pathlib.Path('app.py').read_text())
f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='external_parse_rutube')
nodes=[n for n in tree.body if (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('EXT_WAVE2_GAME','VIDEO_OTHER_GAME') for t in n.targets)) or (isinstance(n,ast.FunctionDef) and n.name=='video_game_scope')]
env=dict(globals());exec(compile(ast.Module(body=[*nodes,f],type_ignores=[]),'app.py','exec'),env);parse=env['external_parse_rutube']
fixture={'results':[{'author':{'id':51080761},'id':'a'*32,'title':'Arizona: новое обновление','publication_ts':'2026-12-23T12:00:00','description':'secret-body'}, {'author':{'id':51080761},'id':'b'*32,'title':'Родина РП'}, {'author':{'id':51080761},'id':'c'*32,'title':'Игра сегодня'}, {'author':{'id':51080761},'id':'d'*32,'title':'Arizona','is_hidden':True},{'author':{'id':51080761},'id':'e'*32,'title':'Arizona','is_adult':True}]}
rows=parse(json.dumps(fixture).encode(),'51080761')
assert len(rows)==2 and rows[0][4]=='Аризона' and rows[1][4]=='Нужна проверка игры' and rows[0][3]=='2026-12-23T12:00:00' and 'secret-body' not in repr(rows)
fixture['results'][0]['author']['id']=2
try:parse(json.dumps(fixture).encode(),'51080761');assert False
except ValueError:pass
print('PASS strict identity and metadata-only, unrelated game/adult/hidden exclusions')
for name,cid,want in [('rutube.json','51080761',9),('rutube-21714835.json','21714835',19),('rutube-24882443.json','24882443',15)]:
 if pathlib.Path(name).is_file():
  rows=parse(pathlib.Path(name).read_bytes(),cid)
  assert len(rows)==want; print('LIVE sample',cid,'kept',len(rows),'explicit',sum(r[4]=='Аризона' for r in rows))
ui=external_table([('rutube.51080761','creator','https://rutube.ru/api/video/person/51080761/?format=json&page=1',1,'OK',0,0,9)],[('title','https://rutube.ru/video/'+'a'*32+'/',100,100,1,1,'2026-12-23T12:00:00','Нужна проверка игры')],'')
assert 'https://rutube.ru/channel/51080761/' in ui and 'Нужна проверка игры' in ui
print('PASS canonical channel links and publication label')
