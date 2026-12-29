// SPDX-License-Identifier: GPL-3.0-only
#include "core.h"
#include "exports.h"
#include <SDL2/SDL.h>
#include <stdio.h>
#define A_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define MAX_BUFFER_SIZE 128
static SDL_Surface *(*decode_cover)(const char *,int);
static void (*receive)(int,int,int,const void *);
// Adapt SDL_image's JPEG loader for the same SDL instance as the renderer.
// Loaded at startup, unloaded only after the original worker has joined.
static int raster_fits(int w,int h);
#ifndef _WIN32
static __typeof__(&SDL_FreeSurface) surface_free;
static __typeof__(&SDL_CreateRGBSurfaceWithFormat) surface_new;
static __typeof__(&SDL_RWFromFile) rw_file;
static __typeof__(&SDL_LoadFunction) function;
static __typeof__(&SDL_LoadObject) object;
static __typeof__(&SDL_UnloadObject) unload;
#define LOAD_JPG_DYNAMIC "/usr/lib/aarch64-linux-gnu/libjpeg.so.8"
#define SDL_FreeSurface surface_free
#define SDL_CreateRGBSurfaceWithFormat surface_new
#define SDL_LoadFunction function
#define SDL_LoadObject object
#define SDL_UnloadObject unload
#define SDL_RWread(s,d,n,k) (s)->read((s),(d),(n),(k))
#define SDL_RWtell(s) (s)->seek((s),0,RW_SEEK_CUR)
#define SDL_RWseek(s,n,k) (s)->seek((s),(n),(k))
#define IMG_SetError(...) ((void)0)
#include "jpeg.inc"
#endif
API int bind_images(void *release,void *create,void *rw,void *fn,void *obj,void *close) {
#ifndef _WIN32
    if (release && create && rw && fn && obj && close) {
        surface_free=release;surface_new=create;rw_file=rw;
        function=fn;object=obj;unload=close;
        return IMG_InitJPG()==0;
    }
#endif
    return 0;
}
static void release_image(SDL_Surface *s) {
#ifndef _WIN32
    if (lib.loaded) {surface_free(s);return;}
#endif
    free(s);
}
static SDL_Surface *load_cover(const char *path,int width) {
#ifndef _WIN32
    if (lib.loaded) {
        SDL_RWops *rw=rw_file(path,"rb");
        if (!rw) return NULL;
        SDL_Surface *out=IMG_LoadJPG_RW(rw,width);
        rw->close(rw);
        if (out) return out;
        // Retain support for unusual, non-JPEG or CMYK art via Pillow.
        SDL_Surface *alt=decode_cover(path,width);
        if (!alt) return NULL;
        out=surface_new(0,alt->w,alt->h,32,SDL_PIXELFORMAT_BGRA32);
        if (out) for (int i=0;i<alt->h;i++)
            memcpy((char *)out->pixels+i*out->pitch,(char *)alt->pixels+i*alt->pitch,alt->pitch);
        free(alt);
        return out;
    }
#endif
    return decode_cover(path,width);
}
#define SDL_DestroySurface release_image
#define deliver(slot,b) receive(slot,b?b->width:0,b?b->height:0,b?b->pixels:NULL)
#include "worker.inc"

// Pillow uses the stock libjpeg decoder. It writes BGRA into a single owned
// allocation, then the unmodified worker-side box filter handles resampling.
API SDL_Surface *decoded(int w,int h,const void *pixels) {
    if (!pixels || !raster_fits(w,h)) return NULL;
    size_t size=(size_t)w*h*4;
    SDL_Surface *s=calloc(1,sizeof(*s)+size);
    if (!s) return NULL;
    s->w=w;s->h=h;s->pitch=4*w;s->pixels=s+1;
    memcpy(s->pixels,pixels,size);
    return s;
}
API int fits(int w,int h) { return raster_fits(w,h); }
static mux_item_t *targets[8];
API void covers_start(SDL_Surface *(*decode)(const char *,int),void (*done)(int,int,int,const void *)) {
    decode_cover=decode;
    receive=done;
    for (int i=0;i<8;i++) {
        targets[i]=mux_box_new(NULL);
        mux_set_data(targets[i],(void *)(intptr_t)i);
    }
}
API int request_cover(int slot,int id,int side) {
    if (slot<0 || slot>=8 || !targets[slot]) return 0;
    mux_item_t *item=targets[slot];
    image_job_t job={.item=item,.generation=image_next_generation(item),.tw=side,.th=side};
    if (id<0 || !raster_fits(side,side)) return 0;
    snprintf(job.path,sizeof(job.path),"art/%d.jpg",id);
    return image_async_enqueue(&job);
}
API void covers_tick(void) { image_async_tick(); }
API void covers_stop(void) {
    image_async_shutdown();
    for (int i=0;i<8;i++) {
        if (targets[i]) mux_remove(targets[i]);
        targets[i]=NULL;
    }
    #ifndef _WIN32
    IMG_QuitJPG();
    #endif
    decode_cover=NULL;
    receive=NULL;
}
