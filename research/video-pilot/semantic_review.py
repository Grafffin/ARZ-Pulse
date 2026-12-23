"""Offline semantic triage for authorized local recordings; never a fact checker."""
import argparse, json, re, time
from pathlib import Path
import numpy as np
from job_review import load_job
from video_radar import validate_words, write_json

QUERIES = {
    "обновление": "Обновление игры, новый контент, изменение правил и механик, патчноут с конкретными деталями.",
    "аукцион": "Итоги торгов на игровом аукционе, предмет торгов, победная ставка, стоимость лота.",
    "экономика": "Изменение рыночных цен, стоимость предметов, спрос и предложение, курс игровой валюты.",
    "серверное событие": "Игровой турнир, событие сервера, открытие нового мира, награды и результаты.",
    "проблема": "Игровой баг или сбой, воспроизведение проблемы, последствия ошибки клиента или сервера.",
    "итоги игрового эксперимента": "Проверка игровой механики на практике, эксперимент, открытие большого количества кейсов и результат.",
    "затраты и прибыль": "Расчет затрат и полученных наград, прибыльность игровой деятельности, числа, доход и расход.",
    "вывод по механике": "Вывод после теста игровой механики; объяснение как она работает и стоит ли использовать."
}
NEGATIVE = [
    "Приветствие и прощание, вступление к ролику, просьба поставить лайк и подписаться.",
    "Реклама, промокод, спонсорская интеграция, общие слова без новой информации.",
    "Молчание, повторение сказанного, разговор ни о чем, обычное перемещение по игре."
]
MODEL_ID = "intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3"

class LocalE5:
    def __init__(self, path, threads=2):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        ort.disable_telemetry_events()
        path = Path(path).resolve(strict=True)
        for file in ("model.onnx","tokenizer.json"):
            if not (path/file).is_file():
                raise ValueError("local model and tokenizer required")
        self.tokenizer=Tokenizer.from_file(str(path/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=1,pad_token="<pad>")
        options=ort.SessionOptions()
        options.intra_op_num_threads=max(1,min(threads,8))
        options.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(path/"model.onnx"),sess_options=options,providers=["CPUExecutionProvider"])
        self.names={i.name for i in self.session.get_inputs()}
        if not {"input_ids","attention_mask"}<=self.names:
            raise ValueError("unexpected inputs")
    def __call__(self, texts):
        output=[]
        for start in range(0,len(texts),8):
            tokens=self.tokenizer.encode_batch(texts[start:start+8])
            ids=np.array([t.ids for t in tokens],dtype=np.int64)
            mask=np.array([t.attention_mask for t in tokens],dtype=np.int64)
            inputs={"input_ids":ids,"attention_mask":mask}
            if "token_type_ids" in self.names:inputs["token_type_ids"]=np.zeros_like(ids)
            hidden=self.session.run(None,inputs)[0]
            if hidden.ndim!=3 or hidden.shape[:2]!=ids.shape:raise ValueError("unexpected model output")
            output.append((hidden*mask[...,None]).sum(1)/mask.sum(1,keepdims=True).clip(min=1))
        return np.concatenate(output,axis=0)

def windows(words):
    # Bound by actual spoken words, overlap 50%, never cross long silence.
    groups=[]
    for w in words:
        if not groups or w["start"]-groups[-1][-1]["end"]>5:groups.append([])
        groups[-1].append(w)
    result=[]
    for g in groups:
        i=0;j=0
        while i<len(g):
            while j<len(g) and g[j]["end"]-g[i]["start"]<=35:j+=1
            if j<=i:j=i+1
            block=g[i:j]
            if len(block)>=10 and block[-1]["end"]-block[0]["start"]>=3:
                result.append(block)
            if j==len(g):break
            i+=max(1,(j-i)//2)
    return result

def normalize(x):
    x=np.asarray(x,dtype=np.float32)
    if x.ndim!=2 or not np.isfinite(x).all():raise ValueError("invalid embeddings")
    norms=np.linalg.norm(x,axis=1,keepdims=True)
    if (norms<=0).any():raise ValueError("zero embedding")
    return x/norms

def rank(words,encoder,limit=30):
    if type(limit) is not int or not 1<=limit<=100:raise ValueError("invalid limit")
    spans=windows(words)
    if not spans:return []
    q=normalize(encoder(["query: "+s for s in list(QUERIES.values())+NEGATIVE]))
    if len(q)!=len(QUERIES)+len(NEGATIVE):raise ValueError("invalid query count")
    result=[]
    for i in range(0,len(spans),32):
        group=spans[i:i+32]
        p=normalize(encoder(["passage: "+" ".join(w["word"] for w in block) for block in group]))
        if len(p)!=len(group) or p.shape[1]!=q.shape[1]:raise ValueError("invalid passage embeddings")
        similarity=p@q.T
        for block,s in zip(group,similarity):
            # Financial/gameplay discussion often resembles auction reports in embedding space.
            # Do not tag an auction without an explicit spoken cue; this is still not verification.
            labels=list(QUERIES)
            allowed=list(range(len(labels)))
            text=" ".join(w["word"] for w in block)
            if not re.search(r"аукцион|торги|торговал.*лот|(?:ставк[аиу]|лот[ауы]?)\b",text,re.I):
                allowed.remove(labels.index("аукцион"))
            topic=max(allowed,key=lambda idx:s[idx])
            neg=float(max(s[len(QUERIES):]))
            score=float(s[topic])
            confidence=[v["probability"] for v in block if v["probability"] is not None]
            result.append(dict(start=round(block[0]["start"],3),end=round(block[-1]["end"],3),
                topic=list(QUERIES)[topic],positive_similarity=round(score,5),
                negative_similarity=round(neg,5),margin=round(score-neg,5),
                low_confidence=not confidence or sum(confidence)/len(confidence)<.65,
                status="requires_review"))
    kept=[]
    for r in sorted(result,key=lambda r:(-r["margin"],-r["positive_similarity"],r["start"])):
        # No overlapping duplicates; no fixed threshold interpreted as probability.
        if r["margin"]<=0:continue
        if any(max(0,min(r["end"],v["end"])-max(r["start"],v["start"])) / min(r["end"]-r["start"],v["end"]-v["start"])>.5 for v in kept):continue
        kept.append(r)
        if len(kept)==limit:break
    return kept

def review(root,job,model,output,threads=2,limit=30):
    row,manifest,info=load_job(root,job,verify_source=True)
    words_file=manifest.parent/"words.json"
    if words_file.is_symlink() or not words_file.is_file() or words_file.stat().st_size>64*1024**2:raise ValueError("invalid local transcript")
    words=validate_words(json.loads(words_file.read_text(encoding="utf-8")),info["duration"])
    t=time.monotonic()
    hits=rank(words,LocalE5(model,threads),limit)
    data=dict(version="0.1",model=MODEL_ID,rights=info["rights"],input_sha256=row["hash"],
              duration=info["duration"],windows=len(windows(words)),candidates=hits,
              elapsed_seconds=round(time.monotonic()-t,3),status="requires_human_review")
    write_json(output,data)
    return {"windows":data["windows"],"candidates":len(hits),"elapsed_seconds":data["elapsed_seconds"]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--job",required=True)
    p.add_argument("--model",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--threads",type=int,default=2);p.add_argument("--limit",type=int,default=30)
    a=p.parse_args()
    print(json.dumps(review(a.root,a.job,a.model,a.output,a.threads,a.limit)))
