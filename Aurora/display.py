"""RG35xxPRO LCD and non-exclusive AXP power key. Never suspend the OS."""
import os, struct, sys, time, subprocess, select
from pathlib import Path
from mustard_core import lib

EVENT = struct.Struct('@llHHi')
DELAYS = (0, 30, 60, 120, 300, 600, 900, 1800)

def external():
    for name in ('/sys/class/extcon/hdmi/state','/sys/class/switch/hdmi/cable.0/state'):
        hdmi=Path(name)
        if hdmi.exists():
            state=hdmi.read_text().strip()
            if 'HDMI=1' in state or state=='1':return True
    return False

def lcd(level=None):
    import fcntl
    with open('/dev/disp', 'rb') as dev:
        def ioctl(cmd, value=0):
            return fcntl.ioctl(dev, cmd, bytearray(struct.pack('@4L', 0, value, 0, 0)))
        if level is not None:
            ioctl(0x102, level)
        return ioctl(0x103)

def guard(level):
    # Only the parent holds the write end. Restore on exit, crash or hang.
    print('ready', flush=True)
    while select.select([sys.stdin], [], [], 6)[0] and os.read(0, 256):
        pass
    if lcd()==0:
        lcd(level)

def power_device():
    if os.name!='posix':return None
    fd=lib.open_power()
    return fd if fd>=0 else None

class Display:
    def __init__(self):
        self.fd=power_device()
        self.down=None
        self.last=time.monotonic()
        self.level=None
        self.proc=None
        self.block=0
        self.ping=0
        self.retry=self.armed=0

    def blank(self):
        self.last=time.monotonic()
        if self.level is not None:
            return
        if self.fd is None:return 'error'
        try:
            if external():
                return 'hdmi'
            level=lcd()
            if not 0 < level <= 256:
                return 'error'
            self.proc=subprocess.Popen([sys.executable,'-B',__file__,str(level)],
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            if not select.select([self.proc.stdout],[],[],1)[0] or self.proc.stdout.readline()!=b'ready\n':
                raise OSError('no watchdog')
            self.level=level
            if lcd(0)!=0:
                raise OSError('not blank')
            self.ping=time.monotonic()
            self.armed=self.ping+lib.arm_ms()/1000
            self.down=None
            return 'blank'
        except OSError:
            self.restore()
            return 'error'

    def restore(self):
        self.last=time.monotonic()
        self.down=None
        self.block=self.last+lib.cooldown()/1000
        try:
            if self.level is not None and lcd(self.level)!=self.level:
                raise OSError('restore')
        except OSError:
            # The watchdog restores independently. Do not accept blind input.
            raise RuntimeError('LCD restoration failed')
        finally:
            if self.proc:
                try:
                    self.proc.stdin.close()
                    self.proc.wait(timeout=.4)
                except (OSError,subprocess.TimeoutExpired):
                    pass
                self.proc=None
            self.level=None
        return 'wake'

    def press(self,value,t):
        if self.level is not None:return
        if value==1 and self.down is None and time.monotonic()>=self.block:
            self.down=t
            self.last=time.monotonic()
        elif value==0 and self.down is not None:
            length=t-self.down
            self.down=None
            now=time.monotonic()
            self.last=now
            if length<0 or now<self.block:
                return
            self.block=now+lib.cooldown()/1000
            if length>=1.6:
                return 'shutdown'
            return self.blank() or 'blank'

    def fault(self):
        self.down=None
        if self.fd is not None:
            try:os.close(self.fd)
            except OSError:pass
            self.fd=None
        if self.level is not None:self.restore()
        self.retry=time.monotonic()+3
        return 'error'

    def tick(self,delay):
        now=time.monotonic()
        if self.fd is None:
            if now>=self.retry:
                self.retry=now+3
                self.fd=power_device()
                self.last=now
            return
        if self.level is not None:
            try:
                if now-self.ping>=1:
                    if external():
                        self.restore();return 'hdmi'
                    if self.proc.poll() is not None or lcd()!=0:return self.fault()
                    os.write(self.proc.stdin.fileno(),b'.')
                    self.ping=now
                if self.armed:
                    # Drain both sides of the arm boundary, including a stalled loop.
                    lib.power_wait(self.fd,1)
                    if now>=self.armed:self.armed=0
                    return
                result=lib.power_wait(self.fd,0)
                if result==0:return self.restore()
                if result!=2:return self.fault()
            except OSError:return self.fault()
            return
        try:
            data=os.read(self.fd,EVENT.size*32)
            if not data or len(data)%EVENT.size:return self.fault()
            for sec,usec,kind,code,value in EVENT.iter_unpack(data):
                if kind==0 and code==3:
                    self.down=None
                    continue
                if kind==1 and code==116:
                    action=self.press(value,sec+usec/1e6)
                    if action:return action
        except BlockingIOError:pass
        except OSError:return self.fault()
        if self.down is not None and now-self.last>10:
            self.down=None
            return 'error'
        if delay in DELAYS and delay and now-self.last>=delay and self.down is None:
            return self.blank()

    def blocked(self):
        return self.level is not None or self.down is not None or time.monotonic()<self.block

    def consume(self):
        if self.blocked():return True
        self.last=time.monotonic()
        return False

    def close(self):
        if self.level is not None:self.restore()
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None

if __name__=='__main__':
    guard(int(sys.argv[1]))
