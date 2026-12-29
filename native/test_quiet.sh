#!/bin/bash
# Use only on the target. All outputs are replaced by ALSA null.
set -eu
if [[ "${1-}" != --private ]]; then
    exec unshare --mount --net --propagation private -- /bin/bash "$0" --private
fi
[[ ! /proc/self/ns/mnt -ef /proc/1/ns/mnt ]]
mount --make-rprivate /
mount -t tmpfs tmpfs /dev/snd
test ! -e /dev/snd/controlC0
test ! -e /dev/snd/pcmC0D0p
cd /mnt/mmc/Aurora
python3 -B - <<'PY'
import session as s
original=s.clock_audio
s.clock_audio=lambda raw: original(raw).replace(b'slave.pcm "aurora_card"',b'slave.pcm "null"')
s.bind_audio()
if b'slave.pcm "aurora_card"' in s.ASOUND.read_bytes():raise RuntimeError('hardware not isolated')
PY
cd "$OLDPWD"
export ALSA_CONFIG_PATH=/usr/share/alsa/alsa.conf
for bits in 32 64;do
    ./probe"$bits"
done
test ! -e /etc/alsa/aurora.play
