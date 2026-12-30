#!/bin/bash
# In a private mount namespace, capture into tmpfs with an ALSA null sink.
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
capture=b'pcm.aurora_test { type file slave.pcm "null" file "/etc/alsa/aurora-test.raw" format "raw" }\n'
s.clock_audio=lambda raw: original(raw).replace(b'slave.pcm "aurora_card"',b'slave.pcm "aurora_test"')+capture
s.bind_audio()
if b'slave.pcm "aurora_card"' in s.ASOUND.read_bytes():raise RuntimeError('hardware not isolated')
PY
cd "$OLDPWD"
export ALSA_CONFIG_PATH=/usr/share/alsa/alsa.conf
for bits in 32 64;do
    ./probe"$bits"
    # The timing pass also leaves a silent recording in the private tmpfs.
    rm -f /etc/alsa/aurora-test.raw
    AURORA_CAPTURE=1 ./probe"$bits"
done
test ! -e /etc/alsa/aurora.play
