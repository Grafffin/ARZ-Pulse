#!/bin/sh
set -eu
[ "$(id -u)" -eq 0 ] || { echo ROOT_REQUIRED; exit 1; }
p=/usr/local/libexec/arzpulse-forum-targeted.py
s=/etc/sudoers.d/arzpulse-forum-targeted
d=/var/lib/arzpulse-targeted-forum
t=$(mktemp -d /root/arzpulse-targeted-v2.XXXXXX)
cp -- /home/arzpulse-deploy/forum-targeted-gateway-v2.py.pending "$t/runner"
printf '%s  %s\n' '22f35a704ba6113252e316b55e8bec693d0f777fb12a3e7ac24d7d5752996be0' "$t/runner" | sha256sum -c -
/usr/bin/python3 -I "$t/runner" --self-test
printf '%s\n' 'arzpulse-deploy ALL=(arzpulse) NOPASSWD: /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-targeted.py, /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-targeted.py --report' > "$t/permission"
chmod 0440 "$t/permission"; visudo -cf "$t/permission"
if test ! -e "$p" && test ! -e "$s" && test ! -e "$d"; then
 install -d -o root -g root -m 0755 /usr/local/libexec
 install -d -o arzpulse -g "$(id -gn arzpulse)" -m 0700 "$d"
 install -o root -g root -m 0644 "$t/runner" "$p"
 install -o root -g root -m 0440 "$t/permission" "$s"
else
 test -f "$p" && test ! -L "$p" && test -f "$s" && test ! -L "$s" && test -d "$d" && test ! -L "$d"
 cmp -s "$t/permission" "$s"
 actual=$(sha256sum "$p" | cut -d ' ' -f1)
 if [ "$actual" = 'd9a3518bb121b1bb94c9b7d6b9071c7b6f036b910878fb0c35e775a4fe613363' ]; then
  if pgrep -u arzpulse -f '^/usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-targeted.py($| )' >/dev/null; then echo STOP_RUNNING_GATEWAY; exit 1; fi
  test ! -e "$p.new" && test ! -L "$p.new"
  install -o root -g root -m 0644 "$t/runner" "$p.new"
  mv -T -- "$p.new" "$p"
 elif [ "$actual" != '22f35a704ba6113252e316b55e8bec693d0f777fb12a3e7ac24d7d5752996be0' ]; then echo STOP_UNKNOWN_INSTALLED_VERSION; exit 1
 fi
fi
visudo -c
echo ARZPULSE_TARGETED_FORUM_V2_READY
