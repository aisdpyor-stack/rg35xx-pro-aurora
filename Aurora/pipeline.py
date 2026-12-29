"""Stock bindings for the muX renderer, image worker and game lookup."""
import ctypes as c
import os
from pathlib import Path
from collections import OrderedDict
from functools import lru_cache
from PIL import Image,ImageDraw
from mustard_core import lib
import painter

def load_sdl():
    # The stock dmenu loader picks the 2.0.12 lib in /usr/lib. Stock also
    # ships a Mali-enabled SDL 2.28 with RenderGeometry. Scope the override
    # to PySDL2 import, and never propagate it to game launchers.
    preferred=Path('/usr/lib/aarch64-linux-gnu')
    env='PYSDL2_DLL_PATH'
    use=os.name=='posix' and env not in os.environ and (preferred/'libSDL2.so').is_file()
    if use:os.environ[env]=str(preferred)
    try:
        import sdl2
        return sdl2
    finally:
        if use:os.environ.pop(env,None)

P=c.c_void_p
I=c.c_int
lib.bind_index.argtypes=[P]*4
lib.bind_index.restype=None
lib.search_exact.argtypes=[c.c_char_p]
lib.search_exact.restype=c.c_char_p
lib.search_values.argtypes=[c.c_char_p,P]
lib.search_values.restype=None

class Catalogue:
    """One immutable, RAM-only index per launcher process."""
    def __init__(self,rows):
        self.ids=tuple(g['i'] for g in rows)
        if not 0<len(rows)<=65535 or len(set(self.ids))!=len(rows):
            raise ValueError('invalid catalogue')
        # The GEN_LOOKUP layout uses offsets, not pointers into Python objects.
        pool=bytearray()
        offsets={}
        def intern(text):
            if '\0' in text:raise ValueError('embedded NUL')
            if text not in offsets:
                offsets[text]=len(pool)
                pool.extend(text.encode()+b'\0')
            return offsets[text]
        groups=[[] for _ in range(36)]
        self.filters={}
        for n,g in enumerate(rows):
            key=str(n)
            value=' '.join(x['s'] for x in [g]+g['alt']).lower()
            groups[int(key[0])].append((key,intern(key),intern(value)))
            for v in [g]+g['alt']:
                self.filters.setdefault((v['k'],v['g']),set()).add(g['i'])
        ranges=[];entries=[];order=[]
        for bucket in groups:
            ranges.extend((len(entries)//2,len(bucket)))
            order.extend(sorted(range(len(bucket)),key=lambda j:bucket[j][0]))
            for _,a,b in bucket:entries.extend((a,b))
        self.tables=(c.create_string_buffer(bytes(pool)),(c.c_uint32*len(entries))(*entries),
                     (c.c_uint32*72)(*ranges),(c.c_uint16*len(order))(*order))
        lib.bind_index(*self.tables)
        for n in range(len(rows)):
            if lib.search_exact(str(n).encode()) is None:raise ValueError('broken index')

    @lru_cache(80)
    def search(self,query):
        terms=query.lower().split()
        hits=set(range(len(self.ids)))
        for word in terms:
            mask=(c.c_ubyte*len(self.ids))()
            lib.search_values(word.encode(),mask)
            hits.intersection_update(i for i,v in enumerate(mask) if v)
        return tuple(v for i,v in enumerate(self.ids) if i in hits)

    @lru_cache(64)
    def select(self,systems,genres):
        if not systems and not genres:return self.ids
        result=set()
        for (s,g),ids in self.filters.items():
            if (not systems or s in systems) and (not genres or g in genres):result.update(ids)
        return tuple(i for i in self.ids if i in result)

Decode=c.CFUNCTYPE(P,c.c_char_p,I)
Receive=c.CFUNCTYPE(None,I,I,I,P)
lib.decoded.argtypes=[I,I,P];lib.decoded.restype=P
lib.covers_start.argtypes=[Decode,Receive]
lib.request_cover.argtypes=[I,I,I]
lib.start_gpu.argtypes=[P,P,I]
lib.draw_page.argtypes=[P,I]
lib.draw_cover.argtypes=[c.c_uint64,I,I,I,I,P]
for name in ('covers_start','covers_tick','covers_stop','draw_page','stop_gpu'):
    getattr(lib,name).restype=None

@Decode
def decode(path,side):
    try:
        with Image.open(path) as image:
            if not lib.fits(*image.size):return
            if image.format=='JPEG' and side<=105:
                image.draft('RGB',((3*side+1)//2,)*2)
            data=image.convert('RGBA').tobytes('raw','BGRA')
            return lib.decoded(*image.size,data)
    except Exception:
        return None

GPU_CALLS='GetRendererInfo ComposeCustomBlendMode CreateTexture SetTextureScaleMode DestroyTexture UpdateTexture RenderFillRectF RenderSetClipRect SetTextureBlendMode SetRenderDrawBlendMode RenderGeometry SetRenderDrawColor GetRenderTarget SetRenderTarget RenderFlush'.split()

class Pipeline:
    def __init__(self,u,s,renderer):
        self.u,self.s,self.renderer=u,s,renderer
        self.gpu=0
        self.commands=0
        self.raw=OrderedDict()
        self.sprites=OrderedDict()
        self.views={}
        self.waiting=[None]*8
        self.active=[]
        self.serial=0
        self.closed=False
        self.changed=False
        self.callback=Receive(self.receive)
        try:
            pointers=(P*len(GPU_CALLS))(*(c.cast(getattr(s,'SDL_'+fn),P) for fn in GPU_CALLS))
            if all(pointers):self.gpu=lib.start_gpu(renderer,pointers,c.sizeof(pointers))
        except (AttributeError,TypeError,c.ArgumentError):pass
        self.layer=painter.Painter(u,s,renderer) if self.gpu else None
        self.native_images=painter.loader(s)
        self.bitmaps={}
        lib.covers_start(decode,self.callback)

    def receive(self,slot,w,h,ptr):
        key=self.waiting[slot]
        if key is None:return
        self.waiting[slot]=None
        self.raw[key]=(w,h,c.string_at(ptr,w*h*4)) if ptr else None
        self.raw.move_to_end(key)
        if len(self.raw)>64:
            evicted,_=self.raw.popitem(last=False)
            if evicted in self.bitmaps:lib.pixels_release(self.bitmaps.pop(evicted))
        self.changed=True

    def poll(self):
        if not any(self.waiting):return False
        self.changed=False
        lib.covers_tick()
        if self.changed:self.schedule()
        return self.changed

    def collect(self,tex):
        requests=[]
        self.u.cover_sink=requests
        try:
            if self.gpu and self.layer.draw(tex):pixels=None
            else:
                if self.layer and id(tex) in self.layer.targets:self.s.SDL_DestroyTexture(self.layer.targets.pop(id(tex)))
                requests.clear()
                pixels=self.u.draw().convert('RGBA').tobytes()
        finally:self.u.cover_sink=None
        self.views[id(tex)]=requests
        return pixels

    def select(self,tex):
        self.active=self.views[id(tex)]
        self.schedule()

    def schedule(self):
        for slot,old in enumerate(self.waiting):
            key=None
            if slot<len(self.active):
                i,x,y,w,focus,base=self.active[slot]
                key=(i,w)
                if key in self.raw and self.raw[key] is None:key=(base,w)
                if key in self.raw:
                    self.raw.move_to_end(key);key=None
            if old==key:continue
            self.waiting[slot]=key
            if not lib.request_cover(slot,*(key or (-1,0))) and key:
                self.waiting[slot]=None
                self.raw[key]=None

    def sprite(self,i,x,y,w,focus,base):
        u=self.u
        key=(i,w)
        if key in self.raw and self.raw[key] is None:key=(base,w)
        raw=self.raw.get(key)
        # Include fallback and theme in the cache key. Never reuse a previous
        # game's pixels for a pending, failed or cancelled request.
        tag=(key,focus,u.mint,u.panel,bool(raw),key in self.raw)
        if tag not in self.sprites:
            a,b=raw[:2] if raw else (w,w)
            pad=5 if focus else 0
            im=Image.new('RGBA',(a+pad*2,b+pad*2))
            d=ImageDraw.Draw(im)
            if focus:d.rounded_rectangle((0,0,im.width-1,im.height-1),7,u.mint)
            if raw:
                im.paste(Image.frombytes('RGBA',(a,b),raw[2],'raw','BGRA'),(pad,pad))
            else:
                d.rounded_rectangle((pad,pad,pad+a-1,pad+b-1),6,u.panel)
                if key in self.raw:
                    title=u.glyph(u.db[base]['t'],20,u.mint)
                    if title.width>w-8:title=title.resize((w-8,title.height))
                    im.paste(title,((im.width-title.width)//2,(im.height-title.height)//2),title)
            self.serial+=1
            self.sprites[tag]=[self.serial,im.width,im.height,im.tobytes('raw','BGRA'),None]
            if len(self.sprites)>64:self.release(self.sprites.popitem(last=False)[1])
        self.sprites.move_to_end(tag)
        return self.sprites[tag]

    def release(self,sprite):
        if sprite[-1]:self.s.SDL_DestroyTexture(sprite[-1])

    def page(self,tex):
        return self.layer.page(tex) if self.layer else tex

    def picture(self,req,dx):
        i,x,y,w,focus,base=req
        key=(i,w)
        if key in self.raw and self.raw[key] is None:key=(base,w)
        raw=self.raw.get(key)
        a,b=raw[:2] if raw else (w,w)
        x+=dx
        if focus:self.layer.box(x-a//2-5,y-b//2-5,a+10,b+10,self.u.mint,7)
        if not raw:
            self.layer.box(x-w//2,y-w//2,w,w,self.u.panel,6)
            if key in self.raw:self.layer.text(x,y,self.u.db[base]['t'],20,self.u.mint,'m',w-8)
            return True
        if key not in self.bitmaps:
            self.bitmaps[key]=lib.pixels_new(*raw)
        return lib.pixels_at(self.bitmaps[key],x-a//2,y-b//2)

    def paint(self,tex,dx):
        if self.gpu:
            lib.draw_page(self.page(tex),dx)
            ok=True
            for req in self.active:
                if self.layer.enabled:
                    if not self.picture(req,dx):ok=False
                    continue
                serial,w,h,pixels,_=self.sprite(*req)
                if not lib.draw_cover(serial,req[1]-w//2+dx,req[2]-h//2,w,h,pixels):ok=False
            self.commands=lib.finish_gpu()
            if self.commands<0:
                lib.stop_gpu();self.gpu=0
            elif ok:return True
        return False

    def copy(self,dx):
        # SDL2 before RenderGeometry or a renderer rejecting geometry.
        s=self.s
        for req in self.active:
            sprite=self.sprite(*req)
            serial,w,h,pixels,tex=sprite
            if not tex:
                tex=s.SDL_CreateTexture(self.renderer,s.SDL_PIXELFORMAT_ARGB8888,s.SDL_TEXTUREACCESS_STATIC,w,h)
                if not tex:raise RuntimeError(s.SDL_GetError())
                sprite[-1]=tex
                if s.SDL_UpdateTexture(tex,None,pixels,w*4):raise RuntimeError(s.SDL_GetError())
                s.SDL_SetTextureBlendMode(tex,s.SDL_BLENDMODE_BLEND)
            s.SDL_RenderCopy(self.renderer,tex,None,s.SDL_Rect(req[1]-w//2+dx,req[2]-h//2,w,h))

    def close(self):
        if self.closed:return
        self.closed=True
        lib.covers_stop()
        for ptr in self.bitmaps.values():lib.pixels_release(ptr)
        self.bitmaps.clear()
        if self.layer:self.layer.close()
        if self.gpu:lib.stop_gpu()
        for sprite in self.sprites.values():self.release(sprite)
        self.callback=None
