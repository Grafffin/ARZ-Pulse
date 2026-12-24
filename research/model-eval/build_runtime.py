"""Reproducible standalone semantic.py from canonical source fragments.
No network/import of inference runtime or paid calls during generation.
`--check` verifies byte equivalence without writing. Default target is local
repository root; use `--output` for an isolated candidate. Never run against
production. The generated runtime is intentionally compatible with old app.py.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import os
from pathlib import Path
import re
import tempfile

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent.parent/'semantic.py'
MARKER='# === ARZPULSE EDITORIAL MODEL RUNTIME (generated) ==='
MODULES=('editorial_policy.py','model_budget_ledger.py','editorial_worker.py')
PARTS=('embeddings.pyfrag','story_benchmark.pyfrag','story_shadow.pyfrag','forum_benchmark.pyfrag')
REQUIRED={
    'Ledger',
    'NoRedirect',
    'OpenRouter',
    'ResultStore',
    'StoryBenchmarkTransport',
    'StoryShadowTransport',
    'Worker',
    'announcement_baseline',
    'announcement_model_needed',
    'announcement_options',
    'announcement_primary_angles',
    'build_packet',
    'canonical',
    'day',
    'forum_benchmark_messages',
    'forum_benchmark_once',
    'forum_benchmark_score',
    'forum_benchmark_summary',
    'global_model_budget_summary',
    'global_model_reservation_allowed',
    'micro',
    'model_fields',
    'required_action',
    'reserve_cost',
    'route',
    'schema',
    'story_benchmark_messages',
    'story_benchmark_once',
    'story_benchmark_reservation',
    'story_benchmark_score',
    'story_benchmark_summary',
    'story_shadow_features',
    'story_shadow_model',
    'story_shadow_once',
    'story_shadow_summary',
    'story_shadow_validate',
    'validate',
    'vectors',
    'verifier',
}
PAID_ENTRYPOINTS=('story_benchmark_once','story_shadow_once','forum_benchmark_once')

def clean_module(source):
    # Local test imports are flattened into the shared generated namespace.
    return re.sub(r'^\s*from (?:__future__|editorial_policy|model_budget_ledger) import [^\n]*\n','\n',source,flags=re.M).strip()

def assemble(here=HERE):
    def part(name):return (here/'runtime_parts'/name).read_text(encoding='utf-8').rstrip()
    base, bench, shadow, forum = (part(name) for name in PARTS)
    modules=['# Source: '+n+'\n'+clean_module((here/n).read_text(encoding='utf-8')) for n in MODULES]
    # Match the historical shipping whitespace deliberately; source is
    # independent of semantic.py and rebuilds the bytes exactly.
    out=base+'\n\n'+MARKER+'\n'+'\n\n\n\n'.join(modules)+'\n\n\n\n'+bench+'\n\n\n'+shadow+'\n\n'+forum+'\n'
    check_contract(out)
    return out.encode('utf-8')

def _calls(node, name):
    return any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==name for n in ast.walk(node))

def check_contract(source):
    tree=ast.parse(source);compile(tree,'semantic.py','exec')
    all_defs=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
    defs={n.name:n for n in all_defs}
    if len(defs)!=len(all_defs):raise ValueError('Duplicate runtime definitions')
    missing=REQUIRED-set(defs)
    if missing:raise ValueError('Missing runtime symbols: '+','.join(sorted(missing)))
    reserve=next((n for n in defs['Ledger'].body if isinstance(n,ast.FunctionDef) and n.name=='reserve'),None)
    if reserve is None or not _calls(reserve,'global_model_reservation_allowed'):raise ValueError('Ledger reserve missing global budget check')
    for name in PAID_ENTRYPOINTS:
        if not _calls(defs[name],'global_model_reservation_allowed'):raise ValueError(name+' missing global budget check')
    constants={n.targets[0].id:n.value for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
    routes=ast.literal_eval(constants['GLOBAL_MODEL_ROUTES'])
    expected_routes=(('production','reservations','created'),('story_benchmark','story_benchmark_runs','started'),('story_shadow','story_shadow_runs','started'),('forum_benchmark','forum_benchmark_runs','started'),('forum_shadow','forum_shadow_runs','started'))
    if routes!=expected_routes:raise ValueError('Global budget route drift')
    for name,expected in [('GLOBAL_MODEL_ROLLING_MICRO',1000000),('DAY_CAP_MICRO',50000),('LIFETIME_CAP_MICRO',200000),
                          ('STORY_BENCH_TOTAL_MICRO',20000),('STORY_SHADOW_DAY_MICRO',15000),('STORY_SHADOW_LIFETIME_MICRO',50000)]:
        if not isinstance(constants.get(name),ast.Constant) or constants[name].value!=expected:raise ValueError('Budget cap drift: '+name)

def write_atomic(path,raw):
    if not path.parent.is_dir():raise ValueError('Missing target directory')
    if path.is_symlink() or path.exists() and not path.is_file():raise ValueError('Refuse non-regular target')
    mode=path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',suffix='.tmp',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            if hasattr(os,'fchmod'):os.fchmod(f.fileno(),mode)
            else:os.chmod(tmp,mode)
            f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.add_argument('--output',type=Path,default=TARGET);a=parser.parse_args(argv)
    out=assemble();target=a.output;sha=hashlib.sha256(out).hexdigest()
    if a.check:
        if not target.is_file() or target.read_bytes()!=out:
            print('RUNTIME DRIFT:',target,'expected SHA256',sha);return 1
        print('RUNTIME MATCH',sha,len(out));return 0
    write_atomic(target,out);print('RUNTIME GENERATED',sha,len(out));return 0
if __name__=='__main__':raise SystemExit(main())
