"""Stock H700 bindings. One sound/power observer per foreground owner."""
import ctypes, os, subprocess, time, threading
from pathlib import Path
from jobs import Job

POWER = Path('/sys/class/power_supply/axp2202-battery')
VOLUME = (0,5,10,16,19,21,23,25,27,29,31)
LIGHT = (5,10,20,50,70,140,200,255)

def read(name):
    try: return (POWER/name).read_text().strip()
    except OSError: return ''

def mixer(*args):
    try:
        return subprocess.check_output(['/usr/bin/amixer','-c0',*args], timeout=.6,
                                       stderr=subprocess.DEVNULL, text=True)
    except (OSError,subprocess.SubprocessError) as exc:
        raise OSError('mixer unavailable') from exc

audio_lock=threading.RLock()

def audible():
    raw=read('openbor_volume')
    return raw.isdecimal() and 0<int(raw)<len(VOLUME)

def switch(name,on):
    control='name='+name+' Switch'
    state=mixer('cget',control)
    target='on' if on else 'off'
    if 'values='+target in state: return
    if 'values='+('off' if on else 'on') not in state: raise OSError('unknown switch')
    if 'values='+target not in mixer('cset',control,'1' if on else '0'):
        raise OSError('audio switch failed')

def route_outputs(level,jack):
    # Mute the amplifier first. Never open it with an unknown jack or a zero gain.
    if not level or jack!=0: switch('SPK',False)
    switch('LINEOUT',bool(level))
    if level and jack==0: switch('SPK',True)

def set_volume(delta):
    with audio_lock:
        old=read('openbor_volume')
        if not old.isdecimal() or int(old)>=len(VOLUME): raise OSError('bad volume')
        level=min(len(VOLUME)-1,max(0,int(old)+delta))
        if level==int(old): return level
        if level==0: route_outputs(0,-1)
        try:
            mixer('sset','lineout volume',str(VOLUME[level]))
            (POWER/'openbor_volume').write_text(str(level))
            if read('openbor_volume')!=str(level): raise OSError('volume readback')
        except OSError:
            mixer('sset','lineout volume',str(VOLUME[int(old)]))
            raise
        return level

def set_light(level):
    import display
    if not 0<=level<len(LIGHT) or display.external(): raise OSError('no internal panel')
    old=display.lcd()
    if not 0<old<=256: raise OSError('panel asleep')
    prior=read('brightness')
    try:
        if display.lcd(LIGHT[level])!=LIGHT[level]: raise OSError('brightness unavailable')
        (POWER/'brightness').write_text(str(level))
        if read('brightness')!=str(level): raise OSError('brightness readback')
    except OSError:
        display.lcd(old)
        if prior.isdecimal(): (POWER/'brightness').write_text(prior)
        raise

def closest(value):
    return min(range(len(LIGHT)),key=lambda i:abs(LIGHT[i]-value))

class Board:
    def __init__(self,limit):
        self.lib=ctypes.CDLL(str(Path(__file__).with_name('runtime.so')))
        self.limit=limit
        self.jack=-1
        self.route_key=None
        self.verify_after=0
        self.led=False
        self.pending=None
        self.next_check=0
        self.notice=''

    def route(self,jack):
        import display
        with audio_lock:
            raw=read('openbor_volume')
            if not raw.isdecimal() or int(raw)>=len(VOLUME): return
            level=int(raw)
            if display.external() and level:
                self.route_key=None
                return
            if jack not in (0,1) and level: return
            key=(jack,bool(level))
            if key==self.route_key and time.monotonic()<self.verify_after: return
            if level and self.route_key and not self.route_key[1]:
                mixer('sset','lineout volume',str(VOLUME[level]))
            route_outputs(level,jack)
            self.route_key=key
            self.verify_after=time.monotonic()+4
            self.jack=jack

    def battery(self):
        status=read('status')
        pct=read('capacity')
        if status not in ('Discharging','Not charging','Charging','Full') or not pct.isdecimal(): return
        edge=self.lib.rt_battery(int(pct),int(status in ('Charging','Full')),self.limit)
        if edge: self.pending=edge>0
        if self.pending is not None:
            (POWER/'lowpwr_led').write_text('1\n' if self.pending else '0\n')
            self.led=self.pending
            self.pending=None

    def sample(self):
        if time.monotonic()<self.next_check: return
        self.next_check=time.monotonic()+.5
        errors=[]
        try: self.route(self.lib.rt_jack())
        except OSError: errors.append('耳机切换失败')
        try: self.battery()
        except OSError: errors.append('低电量灯不可用')
        self.notice=' '.join(errors)
        return self.jack,self.notice

    def close(self):
        if self.led:
            try: (POWER/'lowpwr_led').write_text('0\n')
            except OSError: pass
            self.lib.rt_battery(100,1,0)
            self.led=False

class Desktop(Board):
    def __init__(self,limit):
        super().__init__(limit)
        self.fd=None
        self.retry=0
        self.events=(ctypes.c_int*64)()
        self.sampler=Job()
        self.audio=Job()
        self.delta=0
        self.lib.rt_reset()

    def keys(self,allow):
        if self.fd is None and time.monotonic()>=self.retry:
            self.retry=time.monotonic()+2
            if Path('/sys/class/input/event1/device/name').read_text().strip()!='ANBERNIC-keys':
                raise OSError('wrong input node')
            self.fd=os.open('/dev/input/event1',os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
            if self.lib.rt_clock(self.fd)!=0:
                os.close(self.fd)
                self.fd=None
                raise OSError('input timestamp clock')
        if self.fd is None: return []
        n=self.lib.rt_keys(self.fd,int(allow),self.events)
        if n<0:
            os.close(self.fd)
            self.fd=None
            self.lib.rt_reset()
            raise OSError('input disconnected')
        return self.events[:n]

    def poll(self,allow,limit):
        self.limit=limit
        sample=self.sampler.take()
        if not self.sampler.busy and time.monotonic()>=self.next_check:
            self.sampler.start(self.sample)
        level=self.audio.take()
        if not allow: self.delta=0
        if self.delta and not self.audio.busy:
            self.audio.start(set_volume,self.delta,writing=True)
            self.delta=0
        return sample,level

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None
        for job in (self.audio,self.sampler):
            if job.busy: job.join()
        super().close()
