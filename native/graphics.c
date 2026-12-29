// SPDX-License-Identifier: GPL-3.0-only
// Late-bind the SDL2 already loaded by PySDL2. Never mix renderer instances.
#include "exports.h"
#define SDL_MAIN_HANDLED
#include <SDL2/SDL.h>
typedef struct {
    __typeof__(&SDL_GetRendererInfo) GetRendererInfo;
    __typeof__(&SDL_ComposeCustomBlendMode) ComposeCustomBlendMode;
    __typeof__(&SDL_CreateTexture) CreateTexture;
    __typeof__(&SDL_SetTextureScaleMode) SetTextureScaleMode;
    __typeof__(&SDL_DestroyTexture) DestroyTexture;
    __typeof__(&SDL_UpdateTexture) UpdateTexture;
    __typeof__(&SDL_RenderFillRectF) RenderFillRectF;
    __typeof__(&SDL_RenderSetClipRect) RenderSetClipRect;
    __typeof__(&SDL_SetTextureBlendMode) SetTextureBlendMode;
    __typeof__(&SDL_SetRenderDrawBlendMode) SetRenderDrawBlendMode;
    __typeof__(&SDL_RenderGeometry) RenderGeometry;
    __typeof__(&SDL_SetRenderDrawColor) SetRenderDrawColor;
    __typeof__(&SDL_GetRenderTarget) GetRenderTarget;
    __typeof__(&SDL_SetRenderTarget) SetRenderTarget;
    __typeof__(&SDL_RenderFlush) RenderFlush;
} renderer_api;
static renderer_api api;
#define SDL_GetRendererInfo api.GetRendererInfo
#define SDL_ComposeCustomBlendMode api.ComposeCustomBlendMode
#include <mux/src/gpu.h>

#undef SDL_CreateTexture
#define SDL_CreateTexture api.CreateTexture
#undef SDL_SetTextureScaleMode
#define SDL_SetTextureScaleMode api.SetTextureScaleMode
#undef SDL_DestroyTexture
#define SDL_DestroyTexture api.DestroyTexture
#undef SDL_UpdateTexture
#define SDL_UpdateTexture api.UpdateTexture
#undef SDL_RenderFillRectF
#define SDL_RenderFillRectF api.RenderFillRectF
#undef SDL_RenderSetClipRect
#define SDL_RenderSetClipRect api.RenderSetClipRect
#undef SDL_SetTextureBlendMode
#define SDL_SetTextureBlendMode api.SetTextureBlendMode
#undef SDL_SetRenderDrawBlendMode
#define SDL_SetRenderDrawBlendMode api.SetRenderDrawBlendMode
#undef SDL_RenderGeometry
#define SDL_RenderGeometry api.RenderGeometry
#undef SDL_SetRenderDrawColor
#define SDL_SetRenderDrawColor api.SetRenderDrawColor
#undef SDL_GetRenderTarget
#define SDL_GetRenderTarget api.GetRenderTarget
#undef SDL_SetRenderTarget
#define SDL_SetRenderTarget api.SetRenderTarget
#undef SDL_RenderFlush
#define SDL_RenderFlush api.RenderFlush
static int render_error;
static void geometry(SDL_Renderer *r,SDL_Texture *tex,const SDL_Vertex *v,int n,const int *idx,int count) {
    if (api.RenderGeometry(r,tex,v,n,idx,count)<0) render_error=1;
}
#undef SDL_RenderGeometry
#define SDL_RenderGeometry geometry
#include "gpu.inc"
#include "picture.inc"
#include "paint.inc"

static mux_painter_t desktop;
static const mux_colour_t white={.red=255,.green=255,.blue=255,.alpha=255};
API int start_gpu(SDL_Renderer *renderer,const renderer_api *ops,int bytes) {
    if (!renderer || gpu_display || !ops || sizeof(api)!=bytes) return 0;
    api=*ops;
    gpu_open(&(mux_display_t){.renderer=renderer,.width=640,.height=480,.antialias=true});
    return gpu_software?1:2;
}
API void draw_page(SDL_Texture *texture,int dx) {
    const mux_rect_t screen={0,0,639,479};
    render_error=0;
    gpu_begin();
    gpu_canvas(&desktop,&screen);
    if (dx) {
        gpu_fill(&desktop,&screen,(mux_colour_t){.red=10,.green=32,.blue=46,.alpha=255});
        const mux_rect_t bands[]={{0,0,639,63},{0,64,639,434},{0,435,639,479}};
        for(int i=0;i<3;i++) {
            mux_rect_t to=area_moved(&bands[i],i==1?dx:0,0);
            gpu_stretch(&desktop,texture,640,480,&bands[i],&to,white,MIX_CLEAR);
        }
    } else gpu_stretch(&desktop,texture,640,480,&screen,&screen,white,MIX_CLEAR);
}
API int draw_cover(uint64_t id,int x,int y,int w,int h,const uint8_t *pixels) {
    const tile_t *tile=atlas_find(ATLAS_IMAGE,((id<<1)|1));
    if (!tile) {
        uint32_t pitch;
        uint32_t *dst=atlas_add(ATLAS_IMAGE,((id<<1)|1),w,h,&pitch,&tile);
        if (!dst) return 0;
        for(int i=0;i<h;i++) memcpy(dst+i*pitch,pixels+i*w*4,w*4);
    }
    gpu_tile(&desktop,tile,NULL,x,y,FLIP_NONE,white,MIX_NORMAL);
    return 1;
}
API int finish_gpu(void) {
    gpu_end();
    image_sweep();
    return render_error?-1:(int)canvas.count;
}
API void stop_gpu(void) {
    if (!gpu_display) return;
    mux_image_forget(NULL);
    if (slots || atlas[0].texture) reset_atlas();
    for(int i=0;i<LAYER_PAGES;i++) {
        if (layers[i].texture) SDL_DestroyTexture(layers[i].texture);
        free(layers[i].commands);
    }
    memset(layers,0,sizeof(layers));
    free(canvas.commands);
    canvas=(page_t){0};
    free(vertices);vertices=NULL;vertex_room=0;
    free(quad_order);quad_order=NULL;
    free(indices);indices=NULL;index_room=0;
    free(discarded);discarded=NULL;discard_room=0;
    free(slots);slots=NULL;slot_room=0;
    gpu_display=NULL;
}

// Retain a single immutable font file for all sizes. Only load the built-in
// font chosen by the launcher, never an untrusted game-supplied path.
static const unsigned char *font_blob;
static size_t font_size;
static mux_font_t *faces[65];
static mux_font_t *face(int n) {
    if (!font_blob || n<8 || n>64) return NULL;
    if (!faces[n]) faces[n]=mux_font_open_data(font_blob,font_size,n,0);
    return faces[n];
}
API int open_type(const unsigned char *data,int bytes) {
    if (font_blob || !data || bytes<1024) return 0;
    font_blob=data;font_size=bytes;
    mux_font_t *f=face(20);
    mux_letter_t letter;
    return f && mux_font_get_letter(f,&letter,0x7cbe,0) && letter.width;
}
API void close_type(void) {
    for (int n=0;n<65;n++) {
        mux_font_close(faces[n]);faces[n]=NULL;
    }
    font_blob=NULL;
}
API int advance(int n,unsigned ch) {
    mux_font_t *f=face(n);
    return f?mux_font_get_letter_width(f,ch,0):0;
}
API void begin_page(unsigned top,unsigned bottom) {
    const mux_rect_t area={0,0,639,479};
    render_error=0;
    gpu_begin();
    gpu_canvas(&desktop,&area);
    mux_box_look_t spec;
    mux_box_look_init(&spec);
    spec.back_colour=mux_hex(top);
    spec.back_blend=mux_hex(bottom);
    spec.back_blend_way=MUX_BLEND_DOWN;
    mux_draw_box(&desktop,&spec,&area);
}
API void box(int x,int y,int w,int h,int r,unsigned colour) {
    mux_box_look_t spec;
    mux_box_look_init(&spec);
    spec.back_colour=mux_hex(colour);
    spec.corner=r;
    mux_draw_box(&desktop,&spec,&(mux_rect_t){x,y,x+w-1,y+h-1});
}
API int caption(int x,int y,int n,unsigned colour,int align,int room,const char *text) {
    if (!text || !*text) return 1;
    const size_t len=strlen(text);
    text_paint_t ink={.alpha=255,.colour=mux_hex(colour)};
    text_run_t run={0};
    for (int size=n;;size--) {
        ink.shape.font=face(size);
        if (!ink.shape.font) {text_run_free(&run);return 0;}
        text_run_shape(&run,text,len,&ink.shape);
        if (!room || run.width<=room || size<=14) break;
    }
    if (room && run.width>room) {
        // Preserve the tail of long labels, including keyboard legends.
        for (uint32_t i=0;i<run.count;i++) run.glyphs[i].x=run.glyphs[i].x*room/run.width;
        run.width=room;
    }
    x-=run.width*align/2;
    const mux_font_t *f=ink.shape.font;
    int high=0,low=0;
    for (uint32_t i=0;i<run.count;i++) {
        mux_letter_t b;
        if (!run.glyphs[i].font || !mux_font_get_letter(run.glyphs[i].font,&b,run.glyphs[i].letter,0)) continue;
        high=MUX_MAX(high,b.height+b.offset_y);
        low=MUX_MIN(low,b.offset_y);
    }
    y+=(high+low)/2-f->height+f->baseline;
    if(n>=29) {
        ink.shadow.enabled=1;ink.shadow.x=1;ink.shadow.alpha=255;ink.shadow.colour=ink.colour;
    }
    paint_run(&desktop,&ink,&run,x,y);
    text_run_free(&run);
    return 1;
}
API mux_bitmap_t *pixels_new(int w,int h,const void *pixels) {
    if (w<1 || h<1 || w>640 || h>480 || !pixels) return NULL;
    mux_bitmap_t *b=mux_bitmap_new(w,h,MUX_PIXELS_ALPHA);
    if (b) memcpy((void *)b->data,pixels,b->size);
    return b;
}
API void pixels_release(mux_bitmap_t *b) {
    if(!b) return;
    mux_image_forget(b);
    mux_bitmap_free(b);
}
API int pixels_at(mux_bitmap_t *b,int x,int y) {
    if(!b) return 0;
    mux_image_look_t spec;
    mux_image_look_init(&spec);
    mux_draw_image(&desktop,&spec,&(mux_rect_t){x,y,x+(int)b->info.width-1,y+(int)b->info.height-1},b);
    picture_t *pic=picture_find(b,false);
    return pic && (pic->texture || picture_tile(pic));
}
