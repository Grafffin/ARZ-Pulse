import ast,pathlib,tempfile,threading,time
from pathlib import Path
from panel_ui import header
t=ast.parse(Path('app.py').read_text())
names={'memory_probe','memory_policy','resource_snapshot','heavy_ok'}
config={'MIB','_resource_lock','_resource_cache','_resource_prev'}
parts=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id in config for v in n.targets)]
env=dict(globals());exec(compile(ast.Module(body=parts,type_ignores=[]),'app.py','exec'),env)
m=1024**2
policy=env['memory_policy'];probe=env['memory_probe']
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'proc';c=Path(t)/'cg';(p/'self').mkdir(parents=True)
 own=c/'system.slice'/'arzpulse.service';own.mkdir(parents=True)
 (p/'meminfo').write_text('MemAvailable: 4800000 kB\n')
 (p/'self/status').write_text('VmRSS: 500000 kB\n')
 (p/'self/cgroup').write_text('0::/system.slice/arzpulse.service\n')
 (own/'memory.current').write_text(str(680*m));(own/'memory.max').write_text(str(1024*m));(own/'memory.events').write_text('oom_kill 2\n')
 (own.parent/'memory.current').write_text(str(1000*m));(own.parent/'memory.max').write_text(str(1200*m))
 s=probe(p,c);assert s['cgroup_headroom']==200*m and s['oom_kill']==2 and s['rss']==500000*1024
 assert policy(s)=='heavy_paused'
 (own.parent/'memory.max').write_text('max')
 s=probe(p,c);assert s['cgroup_headroom']==344*m and policy(s)=='normal'
 for head,expected in [(250,'heavy_paused'),(95,'critical'),(350,'normal')]:
  s['cgroup_headroom']=head*m;assert policy(s)==expected
 s['cgroup_headroom']=270*m;assert policy(s,'heavy_paused')=='heavy_paused'
 s['cgroup_headroom']=330*m;assert policy(s,'heavy_paused')=='normal'
 s['cgroup_headroom']=120*m;assert policy(s,'critical')=='critical'
 s['cgroup_headroom']=180*m;assert policy(s,'critical')=='heavy_paused'
 # shared host pressure matters even with no child cap
 s['host_available']=380*m;s['cgroup_headroom']=None;assert policy(s)=='critical'
 s['host_available']=None;assert policy(s)=='unknown'
 print('PASS real cgroup fixture including ancestor cap, current RSS, OOM count, host pressure and hysteresis')
 env['memory_probe']=lambda:dict(host_available=4096*m,cgroup_headroom=350*m)
 assert env['heavy_ok']()
 env['memory_probe']=lambda:dict(host_available=4096*m,cgroup_headroom=200*m)
 assert not env['heavy_ok']()
 env['memory_probe']=lambda:dict(host_available=4096*m,cgroup_headroom=330*m)
 assert env['heavy_ok']()
 assert 'RAM сервиса' in header('video',0,0,9,500,0.5,True,dict(rss=500*m,cgroup_used=680*m,cgroup_limit=1024*m,host_available=4096*m,state='normal'))
 print('PASS fresh memory check, recovery and admin metric')
