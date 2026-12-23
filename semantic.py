"""Optional CPU-only multilingual embeddings; no remote inference."""
import os, time, struct, hashlib
from pathlib import Path
MODEL=Path(__file__).parent/'models'/'e5-small'
_encoder=None
_retry=0
status='Ожидание модели'
def vectors(candidates, db):
 global _encoder,_retry,status
 if time.monotonic()<_retry:return {}
 try:
  import numpy as np
  import onnxruntime as ort
  from tokenizers import Tokenizer
  if _encoder is None:
   opts=ort.SessionOptions();opts.intra_op_num_threads=1;opts.inter_op_num_threads=1
   tok=Tokenizer.from_file(str(MODEL/'tokenizer.json'));tok.enable_truncation(max_length=192);tok.enable_padding()
   _encoder=(tok,ort.InferenceSession(str(MODEL/'model.onnx'),sess_options=opts,providers=['CPUExecutionProvider']))
  tok,session=_encoder
  with db() as c:
   c.execute('CREATE TABLE IF NOT EXISTS embeddings(chat INTEGER,id INTEGER,digest TEXT,vec BLOB,PRIMARY KEY(chat,id))')
   c.execute('DELETE FROM embeddings WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.chat=embeddings.chat AND m.id=embeddings.id AND m.ts>?)',(int(time.time())-86400,))
   cached={(a,b):(d,v) for a,b,d,v in c.execute('SELECT chat,id,digest,vec FROM embeddings')}
  result={}; pending=[]
  for row in candidates:
   key=row[:2];s=row[3];digest=hashlib.sha256(s.encode()).hexdigest();old=cached.get(key)
   if old and old[0]==digest and len(old[1])==384:result[key]=np.frombuffer(old[1],dtype=np.int8).astype(np.float32)/127
   else:pending.append((key,digest,s))
  for start in range(0,min(len(pending),32),8):
   batch=pending[start:start+8]; enc=tok.encode_batch(['passage: '+x[2][:4000] for x in batch]); mask=np.array([x.attention_mask for x in enc],dtype=np.int64); inputs={'input_ids':np.array([x.ids for x in enc],dtype=np.int64),'attention_mask':mask,'token_type_ids':np.array([x.type_ids for x in enc],dtype=np.int64)}
   hidden=session.run(None,{x.name:inputs[x.name] for x in session.get_inputs()})[0]; v=(hidden*mask[:,:,None]).sum(1)/mask.sum(1)[:,None];v=v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-9)
   with db() as c:
    for (key,digest,_),vec in zip(batch,v):
     q=np.clip(np.rint(vec*127),-127,127).astype(np.int8);c.execute('INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?)',(*key,digest,q.tobytes()));result[key]=q.astype(np.float32)/127
  status=f'Локальная E5: {len(result)}/{len(candidates)} векторов';return result
 except Exception as e:
  status='Режим правил: '+type(e).__name__;_retry=time.monotonic()+300;return {}
