"""Bind the stock font file and SDL_image to the native muX painter."""
import ctypes as c
from functools import lru_cache
from pathlib import Path
import os
from mustard_core import lib

P=c.c_void_p
I=c.c_int
for name,args in {'open_type':[P,I],'caption':[I]*6+[c.c_char_p],
                  'bind_fonts':[P,P],'advance':[I,I],'pixels_at':[P,I,I]}.items():
    getattr(lib,name).argtypes=args
for name,args in {'begin_page':[I,I],'box':[I]*6,'close_type':[],'pixels_release':[P],
                  'tab_slide':[I]}.items():
    getattr(lib,name).argtypes=args
    getattr(lib,name).restype=None
lib.pixels_new.argtypes=[I,I,P]
lib.pixels_new.restype=P
libs=Path('/usr/lib/aarch64-linux-gnu')

@lru_cache(None)
def load(soname):
    return c.CDLL(str(libs/soname))

lib.bind_images.argtypes=[P]*6
def loader(s):
    if not libs.exists():return False
    try:
        return bool(lib.bind_images(s.SDL_FreeSurface,s.SDL_CreateRGBSurfaceWithFormat,s.SDL_RWFromFile,
                                    s.SDL_LoadFunction,s.SDL_LoadObject,s.SDL_UnloadObject))
    except (AttributeError,TypeError,c.ArgumentError):return False

@lru_cache(64)
def rgb(colour):
    if isinstance(colour,str):return int(colour[1:],16)
    return int.from_bytes(bytes(colour),'big')

class Painter:
    def __init__(self,u,s,renderer):
        self.u,self.s,self.ren=u,s,renderer
        self.targets={}
        self.icons={}
        self.blob=None
        self.bound=False
        self.enabled=False
        if not s.SDL_RenderTargetSupported(renderer):return
        try:
            if libs.exists():
                self.bound=bool(lib.bind_fonts(load('libfreetype.so.6')._handle,load('libharfbuzz.so.0')._handle))
            # Share one immutable byte buffer between all point sizes.
            path=Path('/mnt/vendor/bin/default.ttf' if os.name!='nt' else 'C:/Windows/Fonts/msyhbd.ttc')
            if os.getenv('AURORA_HOST_TEST')=='1' and os.getenv('AURORA_TEST_FONT'):
                path=Path(os.environ['AURORA_TEST_FONT'])
            self.blob=path.read_bytes()
            self.enabled=bool(lib.open_type(self.blob,len(self.blob)))
        except OSError:pass

    def icon(self,im,x,y):
        key=id(im)
        if key not in self.icons:
            ptr=lib.pixels_new(*im.size,im.tobytes('raw','BGRA'))
            self.icons[key]=(im,ptr)
        if not lib.pixels_at(self.icons[key][1],x,y):self.failed=True

    def text(self,x,y,t,n,c,align,width):
        if not lib.caption(x,y,n,rgb(c),{'l':0,'m':1,'r':2}[align],width,str(t).encode()):
            self.failed=True

    def box(self,x,y,w,h,c,r):
        lib.box(x,y,w,h,r,rgb(c))

    def page(self,tex):
        return self.targets.get(id(tex),tex)

    def draw(self,tex):
        if not self.enabled:return False
        u,s=self.u,self.s
        key=id(tex)
        target=self.targets.get(key)
        if not target:
            target=s.SDL_CreateTexture(self.ren,s.SDL_PIXELFORMAT_ARGB8888,s.SDL_TEXTUREACCESS_TARGET,640,480)
            if not target:return False
            self.targets[key]=target
        if s.SDL_SetRenderTarget(self.ren,target):
            s.SDL_DestroyTexture(self.targets.pop(key))
            return False
        self.failed=False
        try:
            _,_,_,a,b=u.console.THEMES[u.prefs.get('theme',0)]
            lib.begin_page(rgb(a),rgb(b))
            u.painter=self
            try:u.draw()
            finally:
                u.painter=None
                if lib.finish_gpu()<0:self.failed=True
        finally:
            if s.SDL_SetRenderTarget(self.ren,None):raise RuntimeError(s.SDL_GetError())
        if self.failed:s.SDL_DestroyTexture(self.targets.pop(key))
        return not self.failed

    def close(self):
        for _,ptr in self.icons.values():lib.pixels_release(ptr)
        self.icons.clear()
        for target in self.targets.values():self.s.SDL_DestroyTexture(target)
        self.targets.clear()
        if self.blob:lib.close_type()
        self.blob=None
        self.enabled=False
