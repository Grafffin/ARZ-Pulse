#!/usr/bin/python3
"""Bounded read-only ARZ Pulse operations export, executed as the service user.
No network calls, secret reads, private messages, production writes, or arbitrary SQL.
Install root-owned and grant sudo only for the exact isolated invocation in documentation.
"""
import collections
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

ROOT = Path("/opt/arzpulse/data")
PROVIDERS = ("forum_thread", "forum_candidate", "forum_result", "official_help", "youtube", "rutube", "vk")
URL = re.compile(r"https://(?:forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/?)|(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|rutube\.ru/video/[a-f0-9]{32}/?|vk\.com/wall-[1-9][0-9]{0,19}_[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+)")
RISK = re.compile(r"(?i)(паспорт|снилс|доксинг|деанон|настоящее имя|реальное имя|адрес проживания|номер телефона|номер карты|пароль|api[_ -]?key|sk-or-v1-|токен доступа|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|https?://|(?:\d[\s()-]*){11,})")
MAX_ROWS = 16000

def select_public(conn, now):
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    args = (*PROVIDERS, now - 7*86400, now, MAX_ROWS+1)
    query = """SELECT provider, title, url, published_label, first_seen, last_seen
      FROM external_entries WHERE provider IN (?,?,?,?,?,?,?)
      AND last_seen >= ? AND first_seen <= ?
      ORDER BY last_seen DESC LIMIT ?"""
    result, skipped = [], collections.Counter()
    count = 0
    for provider, title, url, date, first, last in conn.execute(query, args):
        count += 1
        if count > MAX_ROWS:
            break
        if not isinstance(url, str) or not URL.fullmatch(url):
            skipped["invalid_url"] += 1
            continue
        if not isinstance(title, str) or RISK.search(title):
            skipped["redacted_or_invalid_title"] += 1
            continue
        # No text bodies or author/account records, only bounded public titles.
        result.append({"provider": provider, "title": " ".join(title.split())[:200],
                       "url": url, "published_label": str(date)[:32] if date else None,
                       "first_seen": first if type(first) is int else None,
                       "last_seen": last if type(last) is int else None})
    return result, dict(skipped), count > MAX_ROWS

def run():
    if len(sys.argv) != 1 or os.geteuid() == 0:
        raise ValueError("non-root exact invocation required")
    now = int(time.time())
    out = {"method":"ops_public_metadata_week_v1", "observed_at":now, "window_days":7,
           "provider_requests":0, "production_writes":0, "sources":{}}
    for name in ("pulse.db", "youtube-cache.db"):
        path = ROOT/name
        if path.is_symlink() or not path.is_file():
            out["sources"][name] = {"state":"missing_or_nonregular"}
            continue
        try:
            with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=5) as conn:
                conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 20000)
                rows, skipped, capped = select_public(conn, now)
            out["sources"][name] = {"state":"ok", "count":len(rows), "skipped":skipped,
                                     "capped":capped, "rows":rows}
        except sqlite3.Error as err:
            out["sources"][name] = {"state":"read_error", "error_class":type(err).__name__}
    print(json.dumps(out, ensure_ascii=False, separators=(",",":")))

if __name__ == "__main__":
    deadline = time.monotonic() + 45
    run()
