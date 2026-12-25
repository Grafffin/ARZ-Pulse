#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ]
R=/opt/arzpulse
[ -f "$R/semantic.py" ]
python3 -m py_compile app.py radar.py semantic.py ocr.py panel_ui.py newsflow.py player_portrait.py
if ! command -v tesseract >/dev/null || ! tesseract --list-langs 2>/dev/null | grep -qx rus; then
 apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng || echo 'OCR dependencies unavailable; collection continues'
fi
backup="$R/backup-v12-$(date +%s)"; mkdir -p "$backup"; cp -a "$R/app.py" "$R/radar.py" "$R/semantic.py" "$R/ocr.py" "$R/panel_ui.py" "$R/newsflow.py" "$R/player_portrait.py" "$backup/"
systemctl stop arzpulse
install -m 644 app.py radar.py semantic.py ocr.py panel_ui.py newsflow.py player_portrait.py telegram-sources.json "$R/"
systemctl start arzpulse
sleep 5
if ! systemctl is-active --quiet arzpulse; then
 journalctl -u arzpulse -n 25 --no-pager
 cp -a "$backup/"*.py "$R/"; systemctl restart arzpulse; exit 1
fi
systemctl status arzpulse --no-pager
