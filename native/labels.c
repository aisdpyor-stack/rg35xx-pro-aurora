// SPDX-License-Identifier: GPL-3.0-only
#include "core.h"
#include "text.inc"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

// Advances are provided by the same FreeType face used to paint the result.
typedef struct { const uint32_t *codes; const uint16_t *widths; int count; } metrics_t;
static bool glyph_width(const mux_font_t *font,mux_letter_t *out,uint32_t ch,uint32_t next) {
    const metrics_t *m=font->data;
    int lo=0,hi=m->count;
    while (lo<hi) {
        int i=(lo+hi)/2;
        if (m->codes[i]<ch) lo=i+1;
        else hi=i;
    }
    if (lo>=m->count || m->codes[lo]!=ch) return false;
    out->advance=m->widths[lo];
    return true;
}
API int label_lines(const char *text,int room,int height,const uint32_t *codes,
                    const uint16_t *widths,int n,int *out,int limit,char *shown) {
    metrics_t metrics={codes,widths,n};
    mux_font_t face={.get_letter=glyph_width,.data=&metrics,.height=height};
    mux_item_t *root=mux_box_new(NULL);
    mux_item_t *item=mux_text_new(root);
    mux_look_font(item,&face,MUX_BODY);
    mux_set_size(item,room,height*limit);
    mux_text_set_fit(item,MUX_FIT_DOTS);
    mux_text_set(item,text);
    mux_layout_now(item);
    const text_item_t *label=(const text_item_t *)item;
    const text_block_t *block=shown_block(label);
    int count=block->count;
    const char *content=shown_text(label);
    // text_prepare may normalize UTF-8. The caller reserves 4 bytes per
    // input byte plus the ellipsis and terminator.
    memcpy(shown,content,strlen(content)+1);
    for (int i=0;i<count && i<limit;i++) {
        out[2*i]=block->lines[i].start;
        out[2*i+1]=block->lines[i].length;
    }
    mux_remove(root);
    return count;
}
