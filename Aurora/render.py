"""Keep the five tab landing frames resident on the SDL renderer."""
import time,os,stat
from pipeline import Pipeline
from mustard_core import lib

class FrameProbe:
    # A root-owned FIFO present at startup is the only opt-in. No key data,
    # SSIDs, text, IDs or paths are logged. A slow reader never blocks a frame.
    def __init__(self):
        self.fd=None
        if os.name!='posix':return
        path='/run/aurora-frame-meter'
        try:
            info=os.lstat(path)
            if info.st_uid!=0 or info.st_mode&0o077 or not stat.S_ISFIFO(info.st_mode):return
            self.fd=os.open(path,os.O_WRONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
            if not os.path.samestat(info,os.fstat(self.fd)):self.close()
            self.until=time.monotonic()+600
        except OSError:self.close()

    def emit(self,kind,*fields):
        if self.fd is None:return
        if time.monotonic()>=self.until:self.close();return
        try:os.write(self.fd,(' '.join(map(str,(kind,time.monotonic_ns(),*fields)))+'\n').encode())
        except OSError:self.close()

    def close(self):
        if self.fd is not None:
            os.close(self.fd);self.fd=None

class Renderer:
    def __init__(self,u,s,ren,live=False):
        self.u,self.s,self.ren=u,s,ren
        self.probe=FrameProbe()
        self.cache={}
        self.pending=[]
        self.slots={}
        self.headers={}
        self.motion=None
        self.tex=self.texture()
        self.scratch=self.tex
        self.idle=0
        self.alpha=255
        self.pipe=Pipeline(u,s,ren) if live else None
        s.SDL_SetRenderDrawColor(ren,10,32,46,255)

    def close(self):
        self.probe.close()
        if self.pipe:self.pipe.close()

    def poll(self):
        return self.pipe and self.pipe.poll()

    def texture(self):
        s=self.s
        tex=s.SDL_CreateTexture(self.ren,s.SDL_PIXELFORMAT_ABGR8888,s.SDL_TEXTUREACCESS_STREAMING,640,480)
        if not tex:raise RuntimeError(s.SDL_GetError())
        return tex

    def prepare(self):
        u=self.u
        return [i for i in (1,4,0,3,2) if i not in self.cache]

    def invalidate(self):
        self.headers.clear()
        self.cache.clear()
        self.pending=self.prepare()

    def upload(self,tex):
        pixels=self.pipe.collect(tex) if self.pipe else self.u.draw().convert('RGBA').tobytes()
        if pixels is None:return
        if self.s.SDL_UpdateTexture(tex,None,pixels,2560):raise RuntimeError(self.s.SDL_GetError())

    def landing(self,tab):
        if tab not in self.cache:
            if tab not in self.slots:self.slots[tab]=self.texture()
            tex=self.slots[tab]
            self.upload(tex)
            self.cache[tab]=tex
            self.headers[tab]=self.u.status
        elif self.headers.get(tab)!=self.u.status:
            self.update_header(self.cache[tab])
            self.headers[tab]=self.u.status
        return self.cache[tab]

    def update_header(self,tex):
        if self.pipe and self.pipe.layer:return self.upload(tex)
        u=self.u
        u.canvas=u.base.crop((0,0,640,64))
        u.d=u.ImageDraw.Draw(u.canvas)
        u.header()
        pixels=u.canvas.convert('RGBA').tobytes()
        if self.s.SDL_UpdateTexture(tex,self.s.SDL_Rect(0,0,640,64),pixels,2560):
            raise RuntimeError(self.s.SDL_GetError())

    def stop(self):
        lib.slide(0)
        self.motion=None

    def preload(self):
        # Run only between input events. Never pollute the selected search or filter.
        if not self.pending:return
        u=self.u
        if u.mode not in ('','keys') or u.platform_filter or u.genre_filter or u.message:return
        saved=u.tab,u.pos,u.mode,u.cursor,u.chars
        try:
            u.tab=self.pending.pop(0)
            u.mode='keys' if u.tab==4 else ''
            u.cursor=u.pos=0
            u.chars=False
            self.landing(u.tab)
        finally:u.tab,u.pos,u.mode,u.cursor,u.chars=saved

    def show(self,direction=0,initial=False):
        u=self.u
        if initial:
            self.invalidate()
        canonical=(not u.pos and not u.message and not u.platform_filter and not u.genre_filter
                   and (u.mode=='' if u.tab!=4 else u.mode=='keys' and not u.chars and not u.cursor))
        if canonical:self.tex=self.landing(u.tab)
        else:
            self.tex=self.scratch
            self.upload(self.tex)
        if self.pipe:self.pipe.select(self.tex)
        now=time.monotonic()
        self.idle=now+.11
        self.motion=direction if direction and not u.prefs.get('still') else None
        lib.tab_slide(direction*23 if self.motion else 0)
        if initial:
            for _ in range(2):
                self.s.SDL_Delay(18)
                self.paint()
        self.paint()
        if initial:self.idle=time.monotonic()+.015

    def paint(self):
        s,ren=self.s,self.ren
        offset=lib.frame()
        if self.motion and not lib.running():self.motion=None
        if self.pipe and self.pipe.paint(self.tex,offset):pass
        else:
            self.copy(offset)
            if self.pipe:self.pipe.copy(offset)
        self.present(offset)

    def copy(self,offset):
        s,ren=self.s,self.ren
        page=self.pipe.page(self.tex) if self.pipe else self.tex
        if offset:
            s.SDL_RenderClear(ren)
            for y,h,dx in ((0,64,0),(64,371,offset),(435,45,0)):
                s.SDL_RenderCopy(ren,page,s.SDL_Rect(0,y,640,h),s.SDL_Rect(dx,y,640,h))
        else:s.SDL_RenderCopy(ren,page,None,None)

    def present(self,offset):
        s,ren=self.s,self.ren
        # The muOS connection animation affects only the network glyph.
        self.alpha=lib.wifi_alpha()
        if self.alpha<255:
            s.SDL_SetRenderDrawBlendMode(ren,s.SDL_BLENDMODE_BLEND)
            x,y,w,h=self.u.network_rect
            s.SDL_SetRenderDrawColor(ren,*self.u.base.getpixel((x,y+h//2)),255-self.alpha)
            s.SDL_RenderFillRect(ren,s.SDL_Rect(x,y,w,h))
            s.SDL_SetRenderDrawBlendMode(ren,s.SDL_BLENDMODE_NONE)
            s.SDL_SetRenderDrawColor(ren,10,32,46,255)
        self.probe.emit('submit',offset)
        s.SDL_RenderPresent(ren)
        self.probe.emit('present',offset,self.pipe.gpu if self.pipe else 0,
                        self.pipe.commands if self.pipe else 0,
                        sum(bool(k) for k in self.pipe.waiting) if self.pipe and self.probe.fd is not None else 0)
