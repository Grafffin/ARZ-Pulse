#!/bin/sh
set -eu
[ "$(id -u)" -eq 0 ] || { echo ROOT_REQUIRED; exit 1; }
p=/usr/local/libexec/arzpulse-forum-targeted.py
s=/etc/sudoers.d/arzpulse-forum-targeted
d=/var/lib/arzpulse-targeted-forum
test ! -e "$p" && test ! -e "$s" && test ! -e "$d"
t=$(mktemp -d /root/arzpulse-targeted.XXXXXX)
cp -- /home/arzpulse-deploy/forum-targeted-gateway-v1.py.pending "$t/runner"
printf '%s  %s\n' 'd9a3518bb121b1bb94c9b7d6b9071c7b6f036b910878fb0c35e775a4fe613363' "$t/runner" | sha256sum -c -
/usr/bin/python3 -I "$t/runner" --self-test
printf '%s\n' 'arzpulse-deploy ALL=(arzpulse) NOPASSWD: /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-targeted.py, /usr/bin/python3 -I /usr/local/libexec/arzpulse-forum-targeted.py --report' > "$t/permission"
chmod 0440 "$t/permission"; visudo -cf "$t/permission"
install -d -o root -g root -m 0755 /usr/local/libexec
install -d -o arzpulse -g "$(id -gn arzpulse)" -m 0700 "$d"
install -o root -g root -m 0644 "$t/runner" "$p"
install -o root -g root -m 0440 "$t/permission" "$s"
visudo -c
echo ARZPULSE_TARGETED_FORUM_READY
