// SPDX-License-Identifier: GPL-3.0-only
// MustardOS widget adapter. Calls are confined to the SDL thread.
#include "core.h"
#include "keys.inc"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

static mux_item_t *keyboard;
static mux_item_t *active_osk(void) { return keyboard; }
static void osk_dispatch(void);
#include "osk.inc"
static void osk_dispatch(void) { osk_apply_selection(keyboard,key_curr); }

static void box_out(int *out,const mux_rect_t *r) {
    out[0]=r->left;
    out[1]=r->top;
    out[2]=mux_rect_width(r);
    out[3]=mux_rect_height(r);
}
static mux_item_t *container(int width,int height,int gx,int gy,const char **map) {
    mux_item_t *root=mux_box_new(NULL);
    mux_item_t *child=map?mux_keys_new(root):mux_box_new(root);
    mux_set_size(child,width,height);
    mux_look_column_gap(child,gx,MUX_BODY);
    mux_look_row_gap(child,gy,MUX_BODY);
    if (map) mux_keys_set(child,map);
    return child;
}
API int flow_boxes(int n,int cols,int w,int h,int gx,int gy,int *out,const int *widths) {
    if (n<1 || n>64 || cols<1 || cols>64) return -1;
    mux_item_t *group=container(widths?640:cols*w+(cols-1)*gx,480,gx,gy,NULL);
    mux_set_flow(group,MUX_FLOW_ACROSS_WRAP);
    for (int i=0;i<n;i++) mux_set_size(mux_box_new(group),widths?widths[i]:w,h);
    mux_layout_now(group);
    for (int i=0;i<n;i++) {
        mux_rect_t r;
        mux_get_rect(mux_get_child(group,i),&r);
        box_out(out+4*i,&r);
    }
    mux_remove(mux_get_root(group));
    return n;
}
API int osk_page(const char **map,int count,int w,int h,int gx,int gy,int *out,
                 int index,int move,int *last) {
    if (count<1 || count>OSK_MAX_BTNS || index<0 || index>=count) return -1;
    keyboard=container(w,h,gx,gy,map);
    const keys_t *grid=(const keys_t *)keyboard;
    int result=-1;
    if (grid->count==count && grid->rows<=OSK_MAX_ROWS) {
        if (out) {
            mux_layout_now(keyboard);
            for(int i=0;i<count;i++) box_out(out+4*i,&grid->keys[i].area);
        }
        key_curr=index;
        last_letter_btn=*last;
        switch (move) {
            case 1:key_left();break;
            case 2:key_right();break;
            case 3:key_up();break;
            case 4:key_down();break;
            default:osk_dispatch();
        }
        *last=last_letter_btn;
        result=mux_keys_get_picked(keyboard);
    }
    mux_remove(mux_get_root(keyboard));
    keyboard=NULL;
    return result;
}

API void edit_field(const char *value,const char *insert,int limit,char *out) {
    mux_item_t *field=mux_field_new(NULL);
    mux_field_set_limit(field,limit);
    mux_field_set_one_line(field,true);
    mux_field_set(field,value);
    if (insert) mux_field_add_text(field,insert);
    else mux_field_remove_letter(field);
    const char *text=mux_field_get(field);
    memcpy(out,text,strlen(text)+1);
    mux_remove(field);
}
API int option_text(const char **labels,int selected,char *out) {
    mux_item_t *item=mux_option_new(NULL);
    for (;*labels;labels++) mux_option_add(item,*labels);
    mux_option_set(item,selected);
    mux_option_get_text(item,out,256);
    int index=mux_option_get(item);
    mux_remove(item);
    return index;
}
