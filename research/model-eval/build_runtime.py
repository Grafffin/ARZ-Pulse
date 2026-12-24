"""Generate the standalone semantic.py worker section for the VPS allowlist.
Prototype modules are the canonical source; no new install-time dependencies.
"""
from pathlib import Path
import re
here=Path(__file__).resolve().parent
target=here.parent.parent/'semantic.py'
marker='# === ARZPULSE EDITORIAL MODEL RUNTIME (generated) ==='
base=target.read_text().split(marker,1)[0].rstrip()
base=base.replace('Optional CPU-only multilingual embeddings; no remote inference.','Optional CPU-only embeddings and opt-in constrained editorial model worker.')
parts=[]
for n in ('editorial_policy.py','model_budget_ledger.py','editorial_worker.py'):
 s=(here/n).read_text()
 s=re.sub(r'^\s*from (?:__future__|editorial_policy|model_budget_ledger) import [^\n]*\n','\n',s,flags=re.M)
 parts.append('# Source: '+n+'\n'+s)
out=base+'\n\n'+marker+'\n'+'\n\n'.join(parts)+'\n'
compile(out,str(target),'exec')
target.write_text(out)
