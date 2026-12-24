"""P11 exact, bounded normalization for already scoped game statements.

Do not infer an actor, merge measures, or turn a compound reply into a final
verdict. The V7 archival parser remains frozen; these are new CaseV1 helpers.
"""
from __future__ import annotations

import re

NOUNS={
    "бан":"бан", "блокировка":"бан", "мут":"мут",
    "деморган":"деморган", "варн":"предупреждение", "предупреждение":"предупреждение",
}
MEASURE=re.compile(
    r"(?P<kind>бан|блокировка|мут|деморган|варн|предупреждение)\s+(?:на\s+)?"
    r"(?P<number>[1-9][0-9]{0,5})\s*(?P<unit>дней|дня|день|сутки|суток|дн\.?|д\."
    r"|минут(?:а|ы|у)?|мин\.?|часов|часа|час|ч\.)(?![\w\d])(?:\.)?",re.I)
SEP=re.compile(r"\s*[,;]\s*")
COMPOUND=re.compile(
    r"^\s*(?:наказание\s+)?выдано\s+верно\s*[,;]\s*но\s+срок\s+"
    r"(?:снижен|сокращ[её]н)\s+до\s+(?P<n>[1-9][0-9]{0,5}|одного|двух|тр[её]х|четыр[её]х|пяти|шести|семи|восьми|девяти|десяти)\s+"
    r"(?P<unit>дней|дня|день|суток|сутки|часов|часа|час|минут|минуты|минуту)\s*\.?\s*$",re.I)
NUMBER_WORDS={"одного":1,"двух":2,"трех":3,"четырех":4,"пяти":5,"шести":6,"семи":7,"восьми":8,"девяти":9,"десяти":10}


def _unit(word):
    word=word.casefold()
    if word.startswith("мин"):return "minutes","минут"
    if word.startswith(("час","ч.")):return "hours","часов"
    return "days","дней"


def normalized_measure_spans(text):
    """Recognize only a complete list of bare measures for the scoped subject.

    Returns canonical parser keys and exact raw character offsets. No prose
    around the list, conditions, names, quotes, or unresolved actors accepted.
    """
    if not isinstance(text,str) or not text.strip() or len(text)>200:
        return None
    pos=len(text)-len(text.lstrip())
    end=len(text.rstrip())
    result=[]
    while pos<end:
        match=MEASURE.match(text,pos)
        if not match:
            return None
        noun=NOUNS[match["kind"].casefold()]
        _,word=_unit(match["unit"])
        key=f"{noun} на {match['number']} {word}"
        result.append((key,match.start(),match.end()))
        pos=match.end()
        if pos==end:break
        sep=SEP.match(text,pos)
        if not sep or sep.end()>=end:
            return None
        pos=sep.end()
    if not result or len(result)>4 or len({key.split(" на ",1)[0] for key,_,_ in result})!=len(result):
        return None
    return result


def compound_sanction_hint(text):
    """Recognize the two explicit predicates; without a known type/target,
    no reduction is assigned to a particular sanction or applied as fact."""
    if not isinstance(text,str) or len(text)>200:return None
    m=COMPOUND.fullmatch(text)
    if not m:return None
    n=m["n"].casefold().replace("ё","е")
    n=int(n) if n.isdigit() else NUMBER_WORDS[n]
    unit,_=_unit(m["unit"])
    return dict(signals=["upheld","changed"],duration_value=n,duration_unit=unit,
                sanction_kind=None,span=[len(text)-len(text.lstrip()),len(text.rstrip())],
                authority_verified=False,publication_ready=False)
