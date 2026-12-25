#!/usr/bin/env python3
"""Simple ARZ Pulse news discovery.

Existing radar candidates -> one inexpensive OpenRouter call -> drafts for review.
No new collector, no automatic publication.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError, URLError

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MAIN_DB = DATA / "pulse.db"
FLOW_DB = DATA / "newsflow.db"
KEY_FILE = DATA / "openrouter-api.key"

MODEL = "deepseek/deepseek-v4.1-flash-1214"
API_URL = "https://openrouter.ai/api/v1/chat/completions"
INTERVAL_SECONDS = 900
MAX_CANDIDATES = 24
MAX_TEXT = 500
MAX_OUTPUT_TOKENS = 3500
RESERVE_MICRO = 5000
DAILY_CAP_MICRO = 100000
MAX_CALLS_PER_DAY = 6
RECENT_TITLES = 8
MAX_INPUT_BYTES = 30000

AZ_RE = re.compile(r"аризон|arizona", re.I)
OTHER_RE = re.compile(
    r"majestic|black[ _-]*russia|blackrussia|gta[ _-]*5|gta[ _-]*6|gta5rp|"
    r"trinity|radmir|радмир|родина|grand[ _-]*mobile|roblox|rmrp|рмрп",
    re.I,
)

SYSTEM_PROMPT = """Ты — редактор новостного паблика об игре Arizona RP.
На вход приходит JSON: {now, candidates, recent_titles}. Каждый кандидат — это
группа похожих публичных сообщений из существующего сборщика: id, score (грубая
оценка локального фильтра, не истина), category, channels, published, text.
Channels/текст — исходные утверждения источников, а не подтверждённые факты.

Найди 0–3 действительно заметные новости ТОЛЬКО про Arizona RP: обновления игры,
экономику, серверные события, официальные объявления, крупные игровые инциденты,
полезные факты для игроков. Новость — это конкретное событие или объявление, а не
просто обсуждение, шутка, вопрос, слух без инфоповода, сравнение характеристик,
пользовательский пост или служебное сообщение сторонних API/ботов/сайтов.
Лучше 0–2 хороших пункта, чем 3 слабых. Объединяй дубликаты одной темы в один
пункт и перечисляй все source_ids. Не повторяй темы из recent_titles.

Не включай другие игры и проекты (Majestic, Black Russia, GTA 5/6 RP, Trinity,
Radmir, Родина, Grand Mobile и т.п.), рекламу, купи-продай, розыгрыши, личные
переписки, мелкие бытовые посты и мнения без события.
Не придумывай факты, числа, имена, причины, последствия или «рекорды». Пиши
осторожно: «сообщают», «по словам источника». Не называй реальные личности.
Если новости нет, верни {"items": []}.

Для каждого пункта верни:
- title: точный цепкий заголовок до 110 символов;
- lead: 1–2 предложения до 300 символов;
- body: 2–4 коротких абзаца до 1200 символов, готовый черновик поста;
- source_ids: только id кандидатов из входа, на которых основан текст (1–4);
- importance: high или medium.
Верни только JSON по заданной схеме."""

FLOW_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 started_at INTEGER NOT NULL,
 finished_at INTEGER,
 status TEXT NOT NULL,
 model TEXT NOT NULL DEFAULT '',
 candidates INTEGER NOT NULL DEFAULT 0,
 drafts INTEGER NOT NULL DEFAULT 0,
 prompt_tokens INTEGER NOT NULL DEFAULT 0,
 completion_tokens INTEGER NOT NULL DEFAULT 0,
 cost_micro INTEGER NOT NULL DEFAULT 0,
 error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS drafts(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 created_at INTEGER NOT NULL,
 title TEXT NOT NULL,
 lead TEXT NOT NULL,
 body TEXT NOT NULL,
 sources_json TEXT NOT NULL,
 importance TEXT NOT NULL DEFAULT 'medium',
 fingerprint TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS drafts_created ON drafts(created_at DESC);
CREATE TABLE IF NOT EXISTS seen(
 event_key TEXT PRIMARY KEY,
 seen_at INTEGER NOT NULL
);
"""


def _cap_micro():
    try:
        value = int(os.environ.get("ARZPULSE_NEWSFLOW_DAILY_MICRO", DAILY_CAP_MICRO))
    except ValueError:
        value = DAILY_CAP_MICRO
    return max(0, value)


def _max_calls():
    try:
        value = int(os.environ.get("ARZPULSE_NEWSFLOW_MAX_CALLS", MAX_CALLS_PER_DAY))
    except ValueError:
        value = MAX_CALLS_PER_DAY
    return max(0, value)


def _flow(path=None):
    path = Path(path or FLOW_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(FLOW_SCHEMA)
    return c


def _main(path=None):
    c = sqlite3.connect(str(path or MAIN_DB), timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    return c


def _iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _fmt_samara(ts):
    return datetime.fromtimestamp(int(ts), timezone(timedelta(hours=4))).strftime("%d.%m.%Y %H:%M UTC+4")


def _clean_text(value, limit):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and not any(
        ord(ch) < 32 and ch not in "\n\t\r" for ch in value
    )


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _candidates(main, flow, now):
    """Build a small, deduplicated list from existing radar_events."""
    seen = {row[0] for row in flow.execute("SELECT event_key FROM seen")}
    try:
        rows = main.execute(
            """SELECT key,score,category,summary,members,updated
               FROM radar_events WHERE updated>=?
               ORDER BY score DESC, updated DESC LIMIT 160""",
            (now - 86400,),
        ).fetchall()
    except sqlite3.Error:
        return []

    out = []
    for row in rows:
        key = row["key"]
        if key in seen:
            continue
        text = (row["summary"] or "").strip()
        if len(text) < 40:
            continue
        try:
            members = json.loads(row["members"])
        except (TypeError, ValueError):
            continue
        if not isinstance(members, list) or not members:
            continue

        channels, sources, latest, spam_seen = [], [], 0, False
        for pair in members[:8]:
            if not (isinstance(pair, list) and len(pair) == 2):
                continue
            chat, mid = pair
            try:
                info = main.execute(
                    """SELECT m.ts,i.username,i.title,coalesce(r.spam,0) AS spam
                       FROM messages m
                       LEFT JOIN channel_info i ON i.peer=m.chat
                       LEFT JOIN radar r ON r.chat=m.chat AND r.id=m.id
                       WHERE m.chat=? AND m.id=?""",
                    (chat, mid),
                ).fetchone()
            except sqlite3.Error:
                continue
            if not info:
                continue
            ts, username, title, spam = info["ts"], info["username"], info["title"], info["spam"]
            if spam:
                spam_seen = True
            latest = max(latest, ts or 0)
            label = (title or username or "").strip()
            if label and label not in channels:
                channels.append(label)
            src = {"title": label or "Источник", "username": username or "", "ts": int(ts or 0)}
            url = ""
            if username and re.fullmatch(r"[A-Za-z0-9_]+", username):
                url = f"https://t.me/{username}/{mid}"
                src["url"] = url
            if src not in sources:
                sources.append(src)
            if len(sources) >= 6:
                break

        if spam_seen or not sources:
            continue
        scope = text + " " + " ".join(channels)
        if OTHER_RE.search(scope) and not AZ_RE.search(text):
            continue
        out.append(
            {
                "id": f"c{len(out) + 1}",
                "score": int(row["score"] or 0),
                "category": row["category"] or "Другое",
                "channels": channels[:4],
                "published": _iso(latest) if latest else "",
                "text": text[:MAX_TEXT],
                "_key": key,
                "_sources": sources,
            }
        )
        if len(out) >= MAX_CANDIDATES:
            break
    return out


def _object(props):
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def _response_schema(ids):
    return _object(
        {
            "items": {
                "type": "array",
                "items": _object(
                    {
                        "title": {"type": "string"},
                        "lead": {"type": "string"},
                        "body": {"type": "string"},
                        "source_ids": {
                            "type": "array",
                            "items": {"type": "string", "enum": ids},
                        },
                        "importance": {"type": "string", "enum": ["high", "medium"]},
                    }
                ),
            }
        }
    )


def _request_body(candidates, recent_titles, now):
    public = [{k: v for k, v in c.items() if not k.startswith("_")} for c in candidates]
    user = json.dumps(
        {"now": _iso(now), "candidates": public, "recent_titles": recent_titles},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    return {
        "model": MODEL,
        "messages": messages,
        "temperature": 0,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "reasoning": {"effort": "low", "exclude": True},
        "provider": {
            "data_collection": "deny",
            "require_parameters": True,
            "allow_fallbacks": False,
            "max_price": {"prompt": 0.05, "completion": 0.60, "request": 0},
        },
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "arz_newsflow",
                "strict": True,
                "schema": _response_schema([c["id"] for c in candidates]),
            },
        },
        "usage": {"include": True},
    }


def _fit_request(candidates, recent_titles, now):
    """Drop the least valuable tail until the serialized prompt fits the cap."""
    selected = list(candidates)
    while selected:
        body = _request_body(selected, recent_titles, now)
        if len(json.dumps(body["messages"], ensure_ascii=False).encode("utf-8")) <= MAX_INPUT_BYTES:
            return selected, body
        if len(selected) == 1:
            break
        selected.pop()
    raise ValueError("input too large")


def _opener():
    return build_opener(ProxyHandler({}))


def _call_openrouter(body, key, opener=None):
    opener = opener or _opener()
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = Request(
        API_URL,
        data=raw,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "HTTP-Referer": "http://127.0.0.1:8788",
            "X-Title": "ARZ Pulse newsflow",
        },
        method="POST",
    )
    try:
        with opener.open(req, timeout=120) as response:
            data = response.read(256001)
    except HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:500]}") from exc
    except URLError as exc:
        raise RuntimeError(f"network: {exc.reason}") from exc
    if len(data) > 256000:
        raise ValueError("response too large")
    try:
        answer = json.loads(data, parse_float=Decimal)
    except (ValueError, TypeError):
        return None, {}, {"model": "", "id": "", "invalid": "bad API JSON"}
    if answer.get("error"):
        raise RuntimeError(str(answer["error"])[:500])
    usage = answer.get("usage") or {}
    meta = {"model": answer.get("model", ""), "id": answer.get("id", "")}
    choice = (answer.get("choices") or [None])[0]
    if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
        meta["invalid"] = "model did not finish"
        return None, usage, meta
    content = (choice.get("message") or {}).get("content")
    if not isinstance(content, str):
        meta["invalid"] = "model returned no content"
        return None, usage, meta
    try:
        parsed = json.loads(content)
    except (ValueError, TypeError) as exc:
        meta["invalid"] = "bad model JSON: " + type(exc).__name__
        return None, usage, meta
    return parsed, usage, meta


def _cost_micro(usage):
    cost = usage.get("cost")
    if cost is not None:
        value = Decimal(str(cost))
        if value.is_finite() and value >= 0:
            return int((value * 1000000).to_integral_value(rounding=ROUND_CEILING))
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    # Conservatively use the provider max_price ceiling when cost is absent.
    return int(
        (Decimal(prompt) * Decimal("0.05") + Decimal(completion) * Decimal("0.60")).to_integral_value(
            rounding=ROUND_CEILING
        )
    )


def _validate(answer, candidates):
    if not isinstance(answer, dict) or not isinstance(answer.get("items"), list):
        raise ValueError("expected items list")
    if len(answer["items"]) > 3:
        raise ValueError("more than three items")
    by_id = {c["id"]: c for c in candidates}
    out, fingerprints = [], set()
    for item in answer["items"]:
        if not isinstance(item, dict):
            raise ValueError("item must be an object")
        title = item.get("title")
        lead = item.get("lead")
        body = item.get("body")
        source_ids = item.get("source_ids")
        importance = item.get("importance")
        if not _clean_text(title, 120) or not _clean_text(lead, 320) or not _clean_text(body, 1800):
            raise ValueError("bad text length")
        if not isinstance(source_ids, list) or not (1 <= len(source_ids) <= 4):
            raise ValueError("bad source_ids")
        if len(set(source_ids)) != len(source_ids) or any(
            not isinstance(s, str) or s not in by_id for s in source_ids
        ):
            raise ValueError("unknown source id")
        if importance not in ("high", "medium"):
            raise ValueError("bad importance")

        sources = []
        for sid in source_ids:
            for src in by_id[sid]["_sources"]:
                if src not in sources:
                    sources.append(src)
        if not sources:
            raise ValueError("no linked source")
        title, lead, body = title.strip(), lead.strip(), body.strip()
        fp = _hash("\n".join((title.casefold(), lead.casefold(), body.casefold())))
        if fp in fingerprints:
            continue
        fingerprints.add(fp)
        out.append(
            {
                "title": title,
                "lead": lead,
                "body": body,
                "sources": sources[:10],
                "importance": importance,
                "fingerprint": fp,
            }
        )
    return out


def _recent_titles(flow):
    return [
        row["title"]
        for row in flow.execute(
            "SELECT title FROM drafts ORDER BY id DESC LIMIT ?", (RECENT_TITLES,)
        )
    ]


def _spent(flow, now):
    row = flow.execute(
        "SELECT coalesce(sum(cost_micro),0) FROM runs WHERE started_at>?", (now - 86400,)
    ).fetchone()
    return int(row[0])


def _read_key(path):
    key = Path(path).read_text(encoding="ascii").strip()
    if not key:
        raise ValueError("empty OpenRouter key")
    return key


def run_cycle(now=None, main_db=None, flow_db=None, key_file=None, cap_micro=None,
              api_call=None, max_calls=None):
    """Run one bounded cycle. Returns a small status dict, never article text."""
    now = int(time.time() if now is None else now)
    cap = _cap_micro() if cap_micro is None else max(0, int(cap_micro))
    call_limit = _max_calls() if max_calls is None else max(0, int(max_calls))
    flow = _flow(flow_db)
    run_id = None
    result = {"status": "error", "candidates": 0, "drafts": 0, "cost_micro": 0}
    try:
        flow.execute("DELETE FROM seen WHERE seen_at<?", (now - 7 * 86400,))
        flow.commit()
        main = _main(main_db)
        try:
            candidates = _candidates(main, flow, now)
        finally:
            main.close()
        result["candidates"] = len(candidates)
        if not candidates:
            flow.execute(
                "INSERT INTO runs(started_at,finished_at,status,model) VALUES(?,?,?,?)",
                (now, now, "no_candidates", MODEL),
            )
            flow.commit()
            result["status"] = "no_candidates"
            return result

        candidates, body = _fit_request(candidates, _recent_titles(flow), now)
        result["candidates"] = len(candidates)

        spent = _spent(flow, now)
        calls_today = flow.execute(
            "SELECT count(*) FROM runs WHERE started_at>? AND cost_micro>0", (now - 86400,)
        ).fetchone()[0]
        if calls_today >= call_limit:
            flow.execute(
                "INSERT INTO runs(started_at,finished_at,status,model,candidates) VALUES(?,?,?,?,?)",
                (now, now, "daily_call_limit", MODEL, len(candidates)),
            )
            flow.commit()
            result.update(status="daily_call_limit", spent_micro=spent, cap_micro=cap)
            return result
        if spent + RESERVE_MICRO > cap:
            flow.execute(
                "INSERT INTO runs(started_at,finished_at,status,model,candidates) VALUES(?,?,?,?,?)",
                (now, now, "budget_blocked", MODEL, len(candidates)),
            )
            flow.commit()
            result.update(status="budget_blocked", spent_micro=spent, cap_micro=cap)
            return result

        key = None
        if api_call is None:
            key = _read_key(key_file or KEY_FILE)
        cur = flow.execute(
            "INSERT INTO runs(started_at,status,model,candidates,cost_micro) VALUES(?,?,?,?,?)",
            (now, "running", MODEL, len(candidates), RESERVE_MICRO),
        )
        run_id = cur.lastrowid
        result.update(run_id=run_id)
        flow.commit()

        if api_call is None:
            answer, usage, meta = _call_openrouter(body, key, _opener())
        else:
            got = api_call(body)
            if isinstance(got, tuple) and len(got) == 3:
                answer, usage, meta = got
            else:
                answer, usage = got
                meta = {}

        cost = _cost_micro(usage or {})
        if not usage:
            cost = RESERVE_MICRO
        flow.execute(
            "UPDATE runs SET cost_micro=?,prompt_tokens=?,completion_tokens=? WHERE id=?",
            (
                cost,
                int((usage or {}).get("prompt_tokens") or 0),
                int((usage or {}).get("completion_tokens") or 0),
                run_id,
            ),
        )
        invalid = meta.get("invalid") if isinstance(meta, dict) else None
        if invalid is None:
            try:
                drafts = _validate(answer, candidates)
            except (ValueError, TypeError, KeyError) as exc:
                invalid = f"{type(exc).__name__}: {exc}"
        if invalid is not None:
            flow.executemany(
                "INSERT OR IGNORE INTO seen(event_key,seen_at) VALUES(?,?)",
                [(c["_key"], now) for c in candidates],
            )
            flow.execute(
                "UPDATE runs SET finished_at=?,status=?,error=? WHERE id=?",
                (now + 1, "invalid_response", str(invalid)[:300], run_id),
            )
            flow.commit()
            result.update(status="invalid_response", error=str(invalid)[:200], cost_micro=cost)
            return result

        inserted = 0
        for draft in drafts:
            try:
                flow.execute(
                    """INSERT INTO drafts(created_at,title,lead,body,sources_json,importance,fingerprint)
                       VALUES(?,?,?,?,?,?,?)""",
                    (
                        now + 2,
                        draft["title"],
                        draft["lead"],
                        draft["body"],
                        json.dumps(draft["sources"], ensure_ascii=False),
                        draft["importance"],
                        draft["fingerprint"],
                    ),
                )
                inserted += 1
            except sqlite3.IntegrityError:
                pass
        flow.executemany(
            "INSERT OR IGNORE INTO seen(event_key,seen_at) VALUES(?,?)",
            [(c["_key"], now) for c in candidates],
        )
        flow.execute(
            "UPDATE runs SET finished_at=?,status=?,drafts=?,error='' WHERE id=?",
            (now + 1, "ok", inserted, run_id),
        )
        flow.commit()
        result.update(status="ok", drafts=inserted, cost_micro=cost, spent_micro=_spent(flow, now))
        return result
    except Exception as exc:  # Keep the worker alive and record a short error only.
        message = f"{type(exc).__name__}: {str(exc)[:300]}"
        try:
            if run_id is not None:
                flow.execute(
                    "UPDATE runs SET finished_at=?,status='error',error=? WHERE id=?",
                    (now + 1, message, run_id),
                )
            else:
                flow.execute(
                    "INSERT INTO runs(started_at,finished_at,status,model,candidates,error) VALUES(?,?,?,?,?,?)",
                    (now, now, "error", MODEL, result.get("candidates", 0), message),
                )
            flow.commit()
        except sqlite3.Error:
            pass
        result.update(status="error", error=message)
        return result
    finally:
        flow.close()


def _usd(micro):
    return f"{micro / 1000000:.4f}"


def render_page(flow_db=None, now=None):
    """Return the small read-only review page."""
    now = int(time.time() if now is None else now)
    flow = _flow(flow_db)
    try:
        drafts = flow.execute("SELECT * FROM drafts ORDER BY id DESC LIMIT 40").fetchall()
        runs = flow.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 5").fetchall()
        spent = _spent(flow, now)
        cap = _cap_micro()
        calls_today = flow.execute(
            "SELECT count(*) FROM runs WHERE started_at>? AND cost_micro>0", (now - 86400,)
        ).fetchone()[0]
        max_calls = _max_calls()
    finally:
        flow.close()

    labels = {
        "ok": "готово",
        "no_candidates": "нет новых кандидатов",
        "budget_blocked": "суточный лимит",
        "daily_call_limit": "лимит запусков на сутки",
        "invalid_response": "ответ модели не прошёл проверку",
        "error": "ошибка",
        "running": "выполняется",
    }
    parts = [
        '<!doctype html><html lang="ru"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="refresh" content="60">',
        "<title>ARZ Pulse — Новости AI</title>",
        "<style>body{margin:0;background:#10131a;color:#e8edf7;font:15px/1.55 system-ui,sans-serif}"
        "main{max-width:980px;margin:0 auto;padding:24px}a{color:#9dbaff}"
        "header,article,section{background:#1a202c;border:1px solid #30394c;border-radius:12px;padding:16px;margin:0 0 12px}"
        "h1,h2{margin:0 0 10px}small,.muted{color:#a1aec4}.tag{display:inline-block;border:1px solid #465b7b;"
        "border-radius:20px;padding:2px 9px;margin-right:6px;font-size:12px}.high{color:#ffd28b}"
        "p{margin:8px 0}ul{margin:8px 0 0;padding-left:20px}.warning{color:#ffd28b}"
        "footer{color:#a1aec4;margin:24px 0}@media(max-width:700px){main{padding:12px}}"
        "</style><main><header><a href=\"/\">← К пульту</a><h1>ARZ Pulse · Новости AI</h1>"
        '<p class="muted">Черновики для ручной проверки. Автопубликация отключена. '
        "Модель: <code>" + escape(MODEL) + "</code> · обновление каждые 15 минут.</p>"
        "<p>Потрачено за 24 ч: <b>" + _usd(spent) + " $</b> из " + _usd(cap)
        + " $. Вызовов модели: " + str(calls_today) + " из " + str(max_calls) + ".</p>",
    ]
    if runs:
        last = runs[0]
        extra = f" · {escape(last['error'])}" if last["error"] else ""
        parts.append(
            '<p class="muted">Последний запуск: '
            + _fmt_samara(last["started_at"])
            + " · "
            + escape(labels.get(last["status"], last["status"]))
            + extra
            + "</p>"
        )
    parts.append("</header>")
    if not drafts:
        parts.append(
            '<section class="warning"><h2>Пока нет черновиков</h2>'
            "<p>Воркер проверит свежие события из существующего радара и добавит сюда найденные новости. "
            "Если новых кандидатов нет, он не тратит деньги на модель.</p></section>"
        )
    for draft in drafts:
        try:
            sources = json.loads(draft["sources_json"])
        except (ValueError, TypeError):
            sources = []
        parts.append("<article>")
        parts.append(
            '<small><span class="tag '
            + escape(draft["importance"])
            + '">'
            + ("важно" if draft["importance"] == "high" else "обычное")
            + "</span>"
            + escape(_fmt_samara(draft["created_at"]))
            + "</small>"
        )
        parts.append("<h2>" + escape(draft["title"]) + "</h2>")
        parts.append("<p><b>" + escape(draft["lead"]) + "</b></p>")
        parts.append("<p>" + escape(draft["body"]).replace("\n", "<br>") + "</p>")
        if sources:
            parts.append('<p class="muted">Источники:</p><ul>')
            for src in sources[:10]:
                url = src.get("url") if isinstance(src, dict) else None
                label = src.get("title") or src.get("username") or "источник"
                if isinstance(url, str) and url.startswith("https://t.me/"):
                    parts.append(
                        '<li><a target="_blank" rel="noopener noreferrer" href="'
                        + escape(url)
                        + '">'
                        + escape(label)
                        + "</a></li>"
                    )
                else:
                    parts.append("<li>" + escape(str(label)) + "</li>")
            parts.append("</ul>")
        parts.append("</article>")
    if runs:
        parts.append("<section><h2>Последние запуски</h2><small>")
        for run in runs:
            parts.append(
                escape(_fmt_samara(run["started_at"]))
                + " · "
                + escape(labels.get(run["status"], run["status"]))
                + f" · кандидатов {run['candidates']} · черновиков {run['drafts']}"
                + f" · {_usd(run['cost_micro'])} $</small><br>"
            )
        parts.append("</section>")
    parts.append("<footer>Ничего не публикуется автоматически. Проверяйте источники и оригиналы.</footer></main></html>")
    return "".join(parts)


def http_response(path):
    """Return (content_type, bytes) for the panel route."""
    q = parse_qs(urlsplit(path).query, max_num_fields=2)
    if q.get("format", ["html"])[0] == "json":
        flow = _flow()
        try:
            drafts = [
                {
                    "title": row["title"],
                    "lead": row["lead"],
                    "body": row["body"],
                    "sources": json.loads(row["sources_json"]),
                    "importance": row["importance"],
                    "created_at": row["created_at"],
                }
                for row in flow.execute("SELECT * FROM drafts ORDER BY id DESC LIMIT 40")
            ]
            runs = [dict(row) for row in flow.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 5")]
        finally:
            flow.close()
        return "application/json; charset=utf-8", json.dumps(
            {"drafts": drafts, "runs": runs}, ensure_ascii=False
        ).encode("utf-8")
    return "text/html; charset=utf-8", render_page().encode("utf-8")


def _preview():
    now = int(time.time())
    flow = _flow()
    main = _main()
    try:
        cands = _candidates(main, flow, now)
        body = _request_body(cands, _recent_titles(flow), now) if cands else None
        print(
            json.dumps(
                {
                    "candidates": len(cands),
                    "ids": [c["id"] for c in cands],
                    "message_bytes": len(
                        json.dumps(body["messages"], ensure_ascii=False).encode("utf-8")
                    )
                    if body
                    else 0,
                    "previews": [
                        {"id": c["id"], "score": c["score"], "channels": c["channels"], "text": c["text"][:160]}
                        for c in cands[:5]
                    ],
                },
                ensure_ascii=False,
            )
        )
    finally:
        main.close()
        flow.close()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--once"]:
        print(json.dumps(run_cycle(), ensure_ascii=False))
        return 0
    if argv == ["--preview"]:
        _preview()
        return 0
    print("usage: newsflow.py --once | --preview")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
