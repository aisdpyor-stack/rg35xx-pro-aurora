"""Read-only regression probe for sustained mute on the internal codec."""
import re,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'Aurora'))
import hardware as h

def check(samples):
    if len(samples)<2: raise ValueError('not enough samples')
    for item in samples:
        if item!=('closed','0',0,'off','off'):
            raise ValueError('unsafe mute state '+str(item))

def capture():
    def control(k):
        return re.search(r'values=(on|off)',h.mixer('cget','name='+k+' Switch'))[1]
    state=Path('/proc/asound/card0/pcm0p/sub0/status').read_text().strip().splitlines()[0]
    gain=int(re.search(r'Mono: (\d+)',h.mixer('sget','lineout volume'))[1])
    return state,h.read('openbor_volume'),gain,control('SPK'),control('LINEOUT')

if __name__=='__main__':
    samples=[]
    for _ in range(10):
        samples.append(capture())
        time.sleep(.15)
    check(samples)
    print('mute verified',len(samples),samples[-1])
