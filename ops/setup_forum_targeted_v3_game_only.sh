#!/bin/sh
set -eu
[ "$(id -u)" = 0 ] || { echo ROOT_REQUIRED; exit 1; }
p=/usr/local/libexec/arzpulse-forum-targeted.py
d=/var/lib/arzpulse-targeted-forum
old=22f35a704ba6113252e316b55e8bec693d0f777fb12a3e7ac24d7d5752996be0
new=674ec91221de426e5664fc93622ac8b3155fd29607b41f57e885d32bef9d426f
src=/home/arzpulse-deploy/forum-targeted-gateway-v3-game-only.py.pending
test -f "$p" && test ! -L "$p" && test "$(stat -c %u "$p")" = 0
test -d "$d" && test ! -L "$d"
test -f "$d/run.lock" && test ! -L "$d/run.lock"
test "$(stat -c %u "$d/run.lock")" = "$(id -u arzpulse)"
actual=$(sha256sum "$p" | cut -d ' ' -f1)
if [ "$actual" = "$new" ]; then echo ARZPULSE_TARGETED_FORUM_V3_ALREADY_LIVE; exit 0; fi
[ "$actual" = "$old" ] || { echo STOP_UNKNOWN_INSTALLED_VERSION; exit 1; }
test -f "$src" && test ! -L "$src"
t=$(mktemp /root/arzpulse-targeted-v3.XXXXXX)
tmp=""
trap 'rm -f -- "$t"; if [ -n "$tmp" ]; then rm -f -- "$tmp"; fi' EXIT
cp -- "$src" "$t"
printf '%s  %s\n' "$new" "$t" | sha256sum -c -
/usr/bin/python3 -I "$t" --self-test
exec 9<>"$d/run.lock"
flock -n 9 || { echo STOP_RUNNING_GATEWAY; exit 1; }
test "$(sha256sum "$p" | cut -d ' ' -f1)" = "$old"
test -d /var/backups/arzpulse-deploy && test ! -L /var/backups/arzpulse-deploy
backup=$(mktemp -d /var/backups/arzpulse-deploy/forum-v3.XXXXXX)
cp -p -- "$p" "$backup/runner-v2.py"
printf '%s  %s\n' "$old" "$backup/runner-v2.py" | sha256sum -c -
tmp=$(mktemp /usr/local/libexec/.arzpulse-forum-v3.XXXXXX)
install -o root -g root -m 0644 -- "$t" "$tmp"
printf '%s  %s\n' "$new" "$tmp" | sha256sum -c -
mv -T -- "$tmp" "$p"
tmp=""
if ! printf '%s  %s\n' "$new" "$p" | sha256sum -c -; then
 tmp=$(mktemp /usr/local/libexec/.arzpulse-forum-rollback.XXXXXX)
 install -o root -g root -m 0644 -- "$backup/runner-v2.py" "$tmp"
 mv -T -- "$tmp" "$p"; tmp=""
 echo ROLLED_BACK; exit 1
fi
printf '%s\n' "ARZPULSE_TARGETED_FORUM_V3_LIVE backup=$backup"
