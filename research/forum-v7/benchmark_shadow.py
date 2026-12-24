"""Synthetic targeted coverage + execution cost; not real-source accuracy."""
import json
import statistics
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from cases.decisions.collector_adapter import compare as v7
from cases.decisions.candidate_v8 import compare as v8

POSITIVES=[
 "Здравствуйте, жалоба принята, ознакомьтесь с ответом.",
 "Добрый день, ваша жалоба отклонена, повторная проверка завершена.",
 "Наказание оставлено в силе, проверка завершена.",
 "Блокировка аккаунта была снята, можете продолжать игру.",
 "Жалоба удовлетворена частично, рассмотрен первый довод.",
 "Мне был выдан бан на 7 дней за нарушение правил.",
 "Игрок был заблокирован на 2 суток.",
 "Меня заблокировали на 12 часов.",
 "Администратор предоставил доказательства.",
 "Доказательства не предоставлены.",
 "Апелляция находится на рассмотрении.",
 "Жалоба оформлена неверно.",
 "Переоформите жалобу по форме.",
 "Нарушений в действиях администратора не выявлено.",
]
NEGATIVES=[
 "Если жалоба принята.","Жалоба принята?","Ранее жалоба принята.",
 "Он сказал, что жалоба отклонена.","Жалоба принята, но решение изменено.",
 "Жалоба не принята.","Жалоба принятая к обсуждению.","«Жалоба принята»",
 "[quote]Жалоба принята[/quote]","Возможно, бан снят.",
 "Игрок не был заблокирован на 2 суток.","Закрыто.","Жалоба рассмотрена.","Отказано.",
]
def _bench(fn,field):
    coverage=sum(bool(fn(x,x,"reply_statement")[field]) for x in POSITIVES)
    neg=sum(bool(fn(x,x,"reply_statement")[field]) for x in NEGATIVES)
    timings={}
    for label,size,repeats in (("short",100,300),("medium",1500,150),("long_approx",60000,40)):
        values=[]
        for i in range(repeats):
            base=POSITIVES[i%len(POSITIVES)]
            t=base+" "+"Прочее описание игрового процесса. "*(max(0,size-len(base))//35)
            start=time.perf_counter_ns();fn(t,t,"reply_statement");values.append((time.perf_counter_ns()-start)/1e6)
        timings[label]=dict(n=len(values),median_ms=round(statistics.median(values),3),p95_ms=round(sorted(values)[int(.95*(len(values)-1))],3),max_ms=round(max(values),3))
    return dict(targeted_positive_with_output=coverage,negative_with_output=neg,timings=timings)
if __name__=="__main__":
 print(json.dumps(dict(method="synthetic_targeted_shadow_benchmark",synthetic_only=True,positive_n=len(POSITIVES),negative_n=len(NEGATIVES),
                       v7=_bench(v7,"facts"),v8=_bench(v8,"candidates"),
                       directly_comparable_accuracy=False,publication_ready=False),ensure_ascii=False,indent=2))
