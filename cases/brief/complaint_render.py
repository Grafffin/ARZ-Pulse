"""Minimal R1 local page, not final P40–P49 visual redesign."""
from html import escape
from urllib.parse import urlencode

def render_complaint(card,deps):
    e=lambda v:escape(str(v),quote=True)
    rows=[]
    for f in card["facts"]:
        rows.append(f'<li><strong>{e(f["section"])}</strong> {e(f["attributed_text"])} '
                    f'<a href="{e(f["source_url"])}" rel="noreferrer">Источник</a> · {e(f["source_date"])}</li>')
    gaps="".join(f"<li>{e(x)}</li>" for x in card["missing"])
    checks="".join(f"<li>{e(x.get('reason','conflict'))}</li>" for x in card["review_checks"])
    old="/editorial-brief?"+urlencode(dict(id=card["event_id"],revision=card["revision"]))
    link="/editorial-complaint-v1?"+urlencode(dict(id=card["event_id"],revision=card["revision"],format="json",token=deps["projection_token"]))
    status="Спорное дело: требуется проверка, общего приговора нет." if card["state"]=="conflict_review" else "Исследование: решение и полномочия не подтверждены."
    return ('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
      '<title>Карточка жалобы</title><style>body{background:#121822;color:#e6edf6;font:16px system-ui;margin:2rem auto;max-width:70rem;padding:0 1rem}a{color:#8ed1ff}li{margin:.5rem 0}section{background:#1b2635;padding:1rem;margin:1rem 0;border-radius:12px;overflow-wrap:anywhere}</style>'
      f'<main><a href="{e(old)}">Прежняя карточка</a> · <a href="{e(link)}">JSON снимок</a><h1>{e(card["headline"])}</h1>'
      f'<p>{e(status)}</p><section><h2>Наблюдения источников</h2><ul>{"".join(rows)}</ul></section>'
      f'<section><h2>Следующая проверка</h2><p>{e(card["next_check"])}</p><ul>{checks}</ul><h3>Недостаёт</h3><ul>{gaps}</ul></section></main></html>')
