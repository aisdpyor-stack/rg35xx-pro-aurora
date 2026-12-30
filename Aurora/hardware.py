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

def ensure_gain(level):
    target=str(VOLUME[level])
    expected='Mono: '+target+' '
    if expected not in mixer('sget','lineout volume'):
        if expected not in mixer('sset','lineout volume',target):
            raise OSError('gain readback')

def route_outputs(level,jack,playing=False):
    # Mute the amplifier first. Never open it with an unknown jack or a zero gain.
    if not level:
        try: switch('SPK',False)
        finally: switch('LINEOUT',False)
    elif jack!=0: switch('SPK',False)
    if playing and not level: ensure_gain(0)
    if level: switch('LINEOUT',True)
    if level and jack==0: switch('SPK',True)

def set_volume(delta,playing=False,*,target=None):
    with audio_lock:
        old=read('openbor_volume')
        if not old.isdecimal() or int(old)>=len(VOLUME): raise OSError('bad volume')
        level=min(len(VOLUME)-1,max(0,int(old)+delta if target is None else target))
        if level==int(old): return level
        if level==0: switch("SPK",False)
        try:
            mixer('sset','lineout volume',str(VOLUME[level]))
            (POWER/'openbor_volume').write_text(str(level))
            if read('openbor_volume')!=str(level): raise OSError('volume readback')
            if level==0: route_outputs(0,-1,playing)
        except OSError:
            if read('openbor_volume')!=old: (POWER/'openbor_volume').write_text(old)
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

def suspend_time():
    # CLOCK_MONOTONIC excludes suspend. CLOCK_BOOTTIME includes it.
    return time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()

class Board:
    playing=False
    gate=None
    def __init__(self,limit,playing=False):
        self.playing=playing
        self.lib=ctypes.CDLL(str(Path(__file__).with_name('runtime.so')))
        self.limit=limit
        self.jack=-1
        self.route_key=None
        self.verify_after=0
        self.sleep=suspend_time()
        self.led=None
        self.pending=None
        self.next_check=0
        self.notice=''

    def route(self,jack):
        try:
            self.apply_route(jack)
        except OSError:
            self.route_key=None
            raise
        finally:
            if self.gate:
                if self.route_key and self.route_key[1] and self.route_key[0] in (0,1):
                    if not self.gate.exists(): self.gate.touch(mode=0o644)
                else: self.gate.unlink(missing_ok=True)

    def apply_route(self,jack,raw=None):
        import display
        with audio_lock:
            if raw is None: raw=read('openbor_volume')
            if not raw.isdecimal() or int(raw)>=len(VOLUME):
                self.route_key=None
                route_outputs(0,-1,self.playing)
                raise OSError('unknown gain')
            level=int(raw)
            if level and display.external():
                switch('SPK',False)
                self.route_key=None
                return
            if jack not in (0,1) and level:
                self.route_key=None
                self.jack=-1
                switch('SPK',False)
                raise OSError('unknown jack')
            key=(jack,level)
            if key==self.route_key and time.monotonic()<self.verify_after: return
            if level and ((self.playing and key!=self.route_key) or (self.route_key and not self.route_key[1])):
                ensure_gain(level)
            self.route_key=None
            route_outputs(level,jack,self.playing)
            self.route_key=key
            self.verify_after=time.monotonic()+4
            self.jack=jack

    def battery(self):
        status=read('status')
        pct=read('capacity')
        if status not in ('Discharging','Not charging','Charging','Full') or not pct.isdecimal() or int(pct)>100: return
        edge=self.lib.rt_battery(int(pct),int(status in ('Charging','Full')),self.limit)
        if edge: self.pending=edge>0
        elif self.led is None and self.pending is None: self.pending=False
        if self.pending is not None:
            (POWER/'lowpwr_led').write_text('1\n' if self.pending else '0\n')
            self.led=self.pending
            self.pending=None

    def sample(self,force=False):
        slept=suspend_time()
        if self.lib.rt_resume(int(force or abs(slept-self.sleep)>.05)):
            self.sleep=slept
            self.route_key=self.led=self.pending=None
            self.next_check=0
        if time.monotonic()<self.next_check: return
        self.next_check=time.monotonic()+self.lib.rt_poll_ms()/1000
        errors=[]
        try: self.route(self.lib.rt_jack())
        except OSError: errors.append('耳机切换失败')
        try: self.battery()
        except OSError: errors.append('低电量灯不可用')
        self.notice=' '.join(errors)
        return self.jack,self.notice

    def close(self):
        if self.gate:
            try:self.gate.unlink(missing_ok=True)
            except OSError:pass
        if self.playing and not audible():
            try: route_outputs(0,-1)
            except OSError: pass
        self.lib.rt_release()
        if self.led or self.pending is not None:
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
        self.resumed=False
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

    def poll(self,allow,limit,wake=False):
        self.limit=limit
        if wake: self.resumed=True
        sample=self.sampler.take()
        if not self.sampler.busy and (self.resumed or time.monotonic()>=self.next_check):
            self.sampler.start(self.sample,self.resumed)
            self.resumed=False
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

class GameKeys(Desktop):
    """Keep native gamepad delivery. Observe the vendor's result before fallback."""
    def __init__(self,limit):
        super().__init__(limit)
        self.playing=True
        self.muted=not audible()
        self.settle=.14
        self.pending_keys={}
        self.reset_levels()

    def reset_levels(self):
        self.pending_keys.clear()
        self.chord=None
        self.last={1:'0' if getattr(self,'muted',False) else read('openbor_volume'),2:read('brightness')}

    def apply_route(self,jack):
        raw=read('openbor_volume')
        if self.muted and raw.isdecimal() and int(raw)>0:
            # The stock controller can write before the observer. Do not open
            # either output until the whole input batch has been committed.
            if 1 in self.pending_keys and self.route_key and self.route_key[1]==0:
                return
            self.route_key=None
            route_outputs(0,-1,True)
            (POWER/'openbor_volume').write_text('0')
            raw='0'
        super().apply_route(jack,raw)
        if self.route_key and 1 not in self.pending_keys:
            self.last[1]=str(self.route_key[1])
            self.muted=self.route_key[1]==0

    def commit_volume(self):
        old,target,_=self.pending_keys[1]
        current=read('openbor_volume')
        if current!=str(target):
            set_volume(target-int(old),playing=True,target=target)
        if read('openbor_volume')!=str(target):
            raise OSError('game volume readback')
        self.last[1]=str(target)
        self.muted=not target
        self.verify_after=0
        self.next_check=0

    def close(self):
        try:
            if 1 in self.pending_keys:
                self.commit_volume()
            if self.muted and audible():
                set_volume(-len(VOLUME),playing=True)
        finally:
            super().close()

    def undo_chord_volume(self,delta):
        if 1 in self.pending_keys: return
        before=self.last[1]
        after=read('openbor_volume')
        if before.isdecimal() and after.isdecimal() and int(after)-int(before)==delta:
            set_volume(-delta,playing=True)

    def dispatch(self):
        now=time.monotonic()
        for code in self.keys(True):
            kind=abs(code)
            if kind not in (1,2): continue
            old=self.last[kind]
            if not old.isdecimal(): continue
            delta=1 if code>0 else -1
            if kind==1:
                self.chord=None
                origin,target,due=self.pending_keys.get(1,(old,int(old),now+self.settle))
                target=max(0,min(len(VOLUME)-1,target+delta))
                self.pending_keys[1]=origin,target,due
                continue
            if 1 not in self.pending_keys:
                self.chord=delta,now+.65
                # PPSSPP may also consume Menu+Volume as a plain volume event.
                # Undo only the conflicting step observed in the same direction.
            if kind not in self.pending_keys or self.pending_keys[kind][1]!=delta:
                self.pending_keys[kind]=old,delta,now+self.settle
        if self.chord:
            delta,until=self.chord
            if now<until: self.undo_chord_volume(delta)
            else: self.chord=None
        for kind,(old,delta,due) in list(self.pending_keys.items()):
            if now<due: continue
            if kind==1:
                try:self.commit_volume()
                finally:del self.pending_keys[1]
                continue
            del self.pending_keys[kind]
            if read('brightness')==old:
                set_light(max(0,min(len(LIGHT)-1,int(old)+delta)))
            self.last[kind]=read('brightness')
            self.next_check=0
