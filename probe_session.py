"""Read-only H700 regression probe. Run during known, continuously playing audio."""
import re
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'Aurora'))
import hardware as h
import session as s

def pcm(status):
    def number(name):
        match=re.search(r'^'+name+r'\s*:\s*(\d+)',status,re.M)
        return int(match[1]) if match else None
    return number('owner_pid'),number('hw_ptr')

def check(samples):
    if len(samples)<2: raise ValueError('not enough samples')
    owner=samples[0][0]
    if owner is None or any(pid!=owner or pos is None for pid,pos,*_ in samples):
        raise ValueError('no continuous PCM owner')
    if any((level,gain,spk,line)!=('0',0,'off','on') for _,_,level,gain,spk,line in samples):
        raise ValueError('muted playback route changed')
    if len({s[1] for s in samples})<2:
        raise ValueError('PCM pointer did not advance')

def capture():
    root=Path('/sys/fs/cgroup/system.slice')/s.UNIT
    def control(k):
        return re.search(r'values=(on|off)',h.mixer('cget','name='+k+' Switch'))[1]
    pid,pos=pcm(Path('/proc/asound/card0/pcm0p/sub0/status').read_text())
    if str(pid) not in (root/'cgroup.procs').read_text().split():
        raise ValueError('not playing in this game unit')
    gain=int(re.search(r'Mono: (\d+)',h.mixer('sget','lineout volume'))[1])
    return pid,pos,h.read('openbor_volume'),gain,control('SPK'),control('LINEOUT')

if __name__=='__main__':
    samples=[]
    for _ in range(5):
        samples.append(capture())
        time.sleep(.12)
    check(samples)
    print('silent playback OK', [item[1] for item in samples])
