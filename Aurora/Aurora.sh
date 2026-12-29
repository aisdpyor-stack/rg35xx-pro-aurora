#!/bin/bash
cd /mnt/mmc/Aurora || exit 1
export HOME=/ TERM=linux
export LD_LIBRARY_PATH=/usr/lib32:/usr/lib:/mnt/vendor/lib
python3 -B ui.py > /tmp/aurora-session.log 2>&1
exit 0
