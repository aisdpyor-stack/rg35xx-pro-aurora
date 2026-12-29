"""ctypes boundary for the pinned MustardOS frontend. No silent fallback."""
import ctypes as c
import os
from pathlib import Path

folder=Path(__file__).resolve().parent
library='mustard.dll' if os.name=='nt' else 'mustard.so'
if os.name=='posix' and (os.uname().machine!='aarch64' or os.getenv('AURORA_HOST_TEST')=='1'):library='mustard_host.so'
lib = c.CDLL(str(folder/library))
lib.bounded.argtypes=[c.c_char_p,c.c_int,c.c_int,c.c_int]
lib.gauge.argtypes=[c.c_char_p,c.c_char_p,c.c_int64,c.c_int64]
lib.slide.restype=None
if os.name=='posix':
    lib.persist.argtypes=[c.c_char_p,c.c_char_p]

def number(value,limit,default=None):
    if not isinstance(value,(int,str)) or isinstance(value,bool):return default
    raw=str(value)
    if not raw or '\0' in raw or not raw.isascii():return default
    n=lib.bounded(raw.encode(),-1,0,limit)
    return n if n>=0 else default

KEYS='- a b c x y z l l2 l3 r r2 r3 select start switch up down left right - - - - prev next'.split()
class Action(c.Structure):
    _fields_=[("code",c.c_int),("text",c.c_char*32)]

Before=c.CFUNCTYPE(c.c_int,c.c_int)
Idle=c.CFUNCTYPE(c.c_int,c.c_int,c.c_int,c.c_int,c.POINTER(Action))
class Driver(c.Structure):
    _fields_=[(name,c.c_void_p) for name in ('wait','poll','ticks','counter','frequency')]+[('before',Before),('idle',Idle)]

lib.frontend.argtypes=[c.c_int,c.POINTER(Driver),c.c_int]
lib.metric.restype=c.c_double
lib.navigate.argtypes=[c.c_int,c.c_int,c.c_int,c.c_uint64]
for name in ('cancel_input','dialogue','seed','connecting'):
    getattr(lib,name).restype=None

def navigate(index,count,delta,disabled=0):
    selected=lib.navigate(index,count,delta,disabled)
    if selected<0:raise ValueError('focus range')
    return selected

def controls(s,primary):
    # SDL has already sampled the pad. Quarantine held inputs until neutral.
    for n in (0,1,3):
        if n<s.SDL_JoystickNumAxes(primary) and abs(s.SDL_JoystickGetAxis(primary,n))>9000:lib.seed(32+n)
    for n in range(min(32,s.SDL_JoystickNumButtons(primary))):
        if s.SDL_JoystickGetButton(primary,n):lib.seed(n)
    if s.SDL_JoystickNumHats(primary) and s.SDL_JoystickGetHat(primary,0):lib.seed(36)
    return s.SDL_JoystickInstanceID(primary)

def configure(prefs):
    return lib.configure(prefs.get('repeat_delay',208),prefs.get('accelerate',96),prefs.get('sticknav',5))

def bindings(s):
    if not lib.layout_ok(c.sizeof(s.SDL_Event),c.sizeof(Action),c.sizeof(Driver)):
        raise RuntimeError('incompatible SDL2 or Python ABI')
    pointers=[c.cast(fn,c.c_void_p) for fn in (s.SDL_WaitEventTimeout,s.SDL_PollEvent,
        s.SDL_GetTicks,s.SDL_GetPerformanceCounter,s.SDL_GetPerformanceFrequency)]
    if not all(pointers) or not s.SDL_GetPerformanceFrequency():
        raise RuntimeError('SDL2 timing unavailable')
    return pointers

def frontend(s,primary,before,idle,capture=False):
    """Run mux_input_task on the SDL thread. Propagate errors after native teardown."""
    errors=[]
    @Before
    def check(due):
        try:return before(due)
        except BaseException as exc:
            errors.append(exc)
            return -1
    @Idle
    def draw(n,batch,neutral,buffer):
        try:
            actions=[]
            for i in range(n):
                code=buffer[i].code
                if not code:
                    text=buffer[i].text.decode('utf8','ignore')
                    if text.isprintable():actions.append((('text',text),False))
                else:actions.append((KEYS[abs(code)],code<0))
            return int(bool(idle(actions,batch,neutral)))
        except BaseException as exc:
            errors.append(exc)
            return 1
    driver=Driver(*bindings(s),check,draw)
    rc=lib.frontend(primary,c.byref(driver),capture)
    if errors:raise errors[0]
    if rc<0:raise RuntimeError('frontend initialization failed')
    if rc:raise SystemExit(42)

from functools import lru_cache

_intp=c.POINTER(c.c_int)
_map=c.POINTER(c.c_char_p)
lib.flow_boxes.argtypes=[c.c_int]*6+[_intp,_intp]
lib.osk_page.argtypes=[_map]+[c.c_int]*5+[_intp,c.c_int,c.c_int,_intp]
lib.edit_field.argtypes=[c.c_char_p,c.c_char_p,c.c_int,c.c_char_p]
lib.edit_field.restype=None
lib.option_text.argtypes=[_map,c.c_int,c.c_char_p]
lib.spatial.argtypes=[c.c_int,c.c_int,_intp,c.c_int,c.c_int]
lib.label_lines.argtypes=[c.c_char_p,c.c_int,c.c_int,c.POINTER(c.c_uint32),
                          c.POINTER(c.c_uint16),c.c_int,_intp,c.c_int,c.c_char_p]

def _boxes(buf):
    return tuple(tuple(buf[j:j+4]) for j in range(0,len(buf),4))

@lru_cache(64)
def flow(n,cols,w,h,gx=0,gy=0,widths=None):
    buf=(c.c_int*(4*n))()
    sizes=None if widths is None else (c.c_int*n)(*widths)
    if lib.flow_boxes(n,cols,w,h,gx,gy,buf,sizes)!=n:raise ValueError('flow')
    return _boxes(buf)

@lru_cache(32)
def _page(text):
    if not 1<=len(text)<=36 or any(ch in text for ch in '\0\n\r'):raise ValueError('key map')
    data=[]
    for i,ch in enumerate(text):
        if i and not i%9:data.append(b'\n')
        data.append(ch.encode())
    return (c.c_char_p*(len(data)+1))(*data)

@lru_cache(32)
def key_boxes(text,w,h,gx,gy):
    buf=(c.c_int*(4*len(text)))()
    if lib.osk_page(_page(text),len(text),w,h,gx,gy,buf,0,0,c.byref(c.c_int(-1)))!=0:
        raise ValueError('key geometry')
    return _boxes(buf)

class Keyboard:
    def __init__(self):
        self.last=c.c_int(-1)
        self.prev=None

    def move(self,text,index,key):
        page=index//36*36
        labels=text[page:page+36]
        if self.prev!=(labels,index):self.last.value=-1
        direction={'left':1,'right':2,'up':3,'down':4}.get(key,0)
        result=lib.osk_page(_page(labels),len(labels),592,240,6,6,None,index-page,direction,c.byref(self.last))
        if not 0<=result<len(labels):raise ValueError('key selection')
        self.prev=(labels,page+result)
        return page+result

def spatial(boxes,index,key):
    dx,dy={'left':(-1,0),'right':(1,0),'up':(0,-1),'down':(0,1)}[key]
    buf=(c.c_int*(4*len(boxes)))(*(v for r in boxes for v in r))
    result=lib.spatial(index,len(boxes),buf,dx,dy)
    if result<0:raise ValueError('spatial navigation')
    return result

def edit(value,insert,limit):
    if not 1<=limit<=255:raise ValueError('field limit')
    buf=c.create_string_buffer(4*limit+1)
    lib.edit_field(value.encode(),None if insert is None else insert.encode(),limit,buf)
    return buf.value.decode()

@lru_cache(128)
def option(labels,index):
    data=(c.c_char_p*(len(labels)+1))(*(s.encode() for s in labels))
    buf=c.create_string_buffer(256)
    actual=lib.option_text(data,max(index,0),buf)
    return actual,buf.value.decode()

def paragraphs(text,width,height,advance,limit=4):
    data=text.encode()
    chars=sorted(set(text+'.'))
    codes=(c.c_uint32*len(chars))(*map(ord,chars))
    widths=(c.c_uint16*len(chars))(*(advance(ch,height) for ch in chars))
    shown=c.create_string_buffer(4*len(data)+4)
    buf=(c.c_int*(2*limit))()
    count=lib.label_lines(data,width,height,codes,widths,len(chars),buf,limit,shown)
    data=shown.value
    if count>limit:raise ValueError('line overflow')
    return tuple(data[a:a+n].decode() for a,n in zip(buf[:count*2:2],buf[1:count*2:2]))
