"""Run C1 against independent Q1 specifications, never read expected results in adapter."""
import json,sys
from pathlib import Path
from radar_v1 import RadarSession
ROOT=Path(__file__).resolve().parents[2]

def run(steps):
    store=RadarSession(mode='synthetic');out=[]
    for raw in steps:
        if raw.get('restart'):store=RadarSession.load(store.dump())
        step={k:raw[k] for k in ('now','signals','links','engagement')}
        projected=store.advance(step)
        out.append({k:projected[k] for k in ('signals','events','engagement','aggregates','alerts')})
    return out
if __name__=='__main__':
    spec=json.loads((ROOT/'tests/replay/scenarios.json').read_text());out={};failed={}
    for s in spec['scenarios']:
        try:out[s['id']]=dict(steps=run(s['steps']),replay_steps=run(s['steps']))
        except Exception as e:failed[s['id']]=type(e).__name__+': '+str(e)
    Path(sys.argv[1]).write_text(json.dumps(out,ensure_ascii=False,indent=2))
    print('Produced',len(out),'of',len(spec['scenarios']),'scenario outputs')
    if failed:print('Assembly failures',failed)
    raise SystemExit(bool(failed))
