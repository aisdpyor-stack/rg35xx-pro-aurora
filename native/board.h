// SPDX-License-Identifier: GPL-3.0-only
// Aurora stock adapter. Compiled from the same sources on Windows and H700.
#define MU_SDL_MAJOR 2
#define SDL_MAIN_HANDLED
#include "common/compat/sdl.h"
#include "common/runtime/perf.h"
#include "types.inc"
#include "modal_types.inc"
#include "noise.inc"

typedef struct { int code; char text[SDL_TEXTINPUTEVENT_TEXT_SIZE]; } Action;
#include "upstream/timing.h"
#define BUDGET 128
typedef struct {
    int (*wait)(SDL_Event *,int);
    int (*poll)(SDL_Event *);
    uint32_t (*ticks)(void);
    uint64_t (*counter)(void), (*frequency)(void);
    int (*before)(int);
    int (*idle)(int,int,int,const Action *);
} Driver;
API int layout_ok(int event_size,int action_size,int driver_size) {
    return event_size==sizeof(SDL_Event) && action_size==sizeof(Action) && driver_size==sizeof(Driver);
}
static Driver driver;
static int key_show;
static mux_nav_type external_nav;
static struct {
    struct {
        struct {int repeat_delay, accelerate, stick_nav, perf_counters;} advanced;
        struct {int low_battery;} power;
    } settings;
} config;
#include "button.inc"
#include "modal.inc"
#include "perf.inc"

// No kernel relocation or virtual pad. Keep the independent raw sources until
// neutral, including the two stock Select aliases. Slots 32..35 are axes, 36 hat.
static SDL_JoystickID primary_instance;
static uint64_t active, locked, sources[37];
static int16_t axes[4];
static int batch, quarantine, blocked, sample_due, action_count, disconnected;
static mux_timer_t *status_timer;
static mux_input_options options;
static Action actions[BUDGET*2+8];

static void init_input_maps(void) {
    const mux_input_type map[]={mux_input_a,mux_input_b,mux_input_y,mux_input_x,
        mux_input_l1,mux_input_r1,mux_input_select,mux_input_start,mux_input_count, // Menu tap/hold is dispatched by muhotkey.
        mux_input_count,mux_input_l2,mux_input_r2};
    for (int i=0;i<32;i++) joy_button_map[i]=i<sizeof(map)/sizeof(*map)?map[i]:mux_input_count;
}
static void collect(mux_input_type t,mux_input_action action) {
    if (action==mux_input_release || action_count>=sizeof(actions)/sizeof(*actions)) return;
    if (action==mux_input_hold && (!config.settings.advanced.repeat_delay || !config.settings.advanced.accelerate
        || t<mux_input_dpad_up || t>mux_input_dpad_right)) return;
    int code=t+1;
    actions[action_count++].code=action==mux_input_hold ? -code : code;
}
API void cancel_input(void) {
    locked |= active;
    clear_input_state();
    input_repeat_deadline=combo_repeat_deadline=0;
    quarantine=1;
    // Let the upstream horizontal suppression and combo latches see neutral.
    handle_inputs(&options);
    handle_combos(&options);
}
API int configure(int delay,int speed,int sticks) {
    config.settings.advanced.repeat_delay=delay;
    config.settings.advanced.accelerate=speed;
    config.settings.advanced.stick_nav=sticks;
    options.nav=get_sticknav_mask(sticks);
    return options.nav;
}
API void dialogue(int on) {
    if (on && !modal_active()) modal_claim(MODAL_MASK_ACKNOWLEDGE);
    if (!on && modal_active()) modal_release();
}
static void sample_status(mux_timer_t *t) { sample_due=1; }
API void connecting(int active);
static void board_open(void) {
    modal_reset();
    cancel_input();
    sample_due=disconnected=0;
    status_timer=mux_timer_new(TIMER_STATUS,sample_status,NULL);
    if (!status_timer) { disconnected=-1; stop_flag=1; }
    fe_perf_init();
}
static void board_close(void) {
    mux_timer_stop(status_timer);
    status_timer=NULL;
    modal_reset();
    connecting(0);
    mux_motion_stop(NULL,NULL);
    cancel_input();
    active=locked=0;
    memset(sources,0,sizeof sources);
    memset(axes,0,sizeof axes);
}
static int before_wait(void) {
    batch=action_count=0;
    const int flags=driver.before(sample_due);
    sample_due=0;
    if (flags<0) return 0;
    blocked=flags&1;
    if (flags&2) { cancel_input(); mux_input_resume(); }
    if (blocked) cancel_input();
    mux_input_set_wait(flags&4 || (quarantine && !blocked) ? 1 : flags&8 ? TIMER_REFRESH_QUIET : IDLE_MS);
    return 1;
}
static void idle(void) {
    if (batch<BUDGET && !blocked && !input_is_suppressed()) quarantine=0;
    if (driver.idle(action_count,batch,active==0 && batch<BUDGET,actions)) stop_flag=1;
}
static void source(int slot,uint64_t bits,int inhibit) {
    if (!bits) { active&=~BIT(slot); locked&=~BIT(slot); }
    else { active|=BIT(slot); if (inhibit) locked|=BIT(slot); }
    sources[slot]=bits;
    pressed=0;
    uint64_t mask=active & ~locked;
    while (mask) { pressed|=sources[__builtin_ctzll(mask)]; mask&=mask-1; }
}
// Seed physical controls already held at SDL startup. No key-down is generated.
API void seed(int slot) {
    if (slot>=0 && slot<37) { active|=BIT(slot); locked|=BIT(slot); }
}
static void dispatch_input_event(const SDL_Event *ev,const mux_input_options *opts) {
    batch++;
    if (ev->type==SDL_EVENT_USER) return;
    uint32_t stamp=ev->common.timestamp;
    int inhibit=blocked || quarantine || input_is_suppressed() ||
        (stamp && (int32_t)(driver.ticks()-stamp)>300);
    switch (ev->type) {
    case SDL_EVENT_QUIT:
    case SDL_EVENT_JOYSTICK_REMOVED:
        if (ev->type==SDL_EVENT_QUIT || ev->jdevice.which==primary_instance)
            disconnected=stop_flag=1;
        return;
    case SDL_EVENT_TEXT_INPUT:
        if (!inhibit && !modal_active() && action_count<sizeof(actions)/sizeof(*actions)) {
            Action *a=&actions[action_count++];
            a->code=0;
            memcpy(a->text,ev->text.text,sizeof a->text);
            a->text[sizeof a->text-1]=0;
        }
        return;
    case SDL_EVENT_JOYSTICK_BUTTON_DOWN:
    case SDL_EVENT_JOYSTICK_BUTTON_UP: {
        int n=ev->jbutton.button;
        if (ev->jbutton.which!=primary_instance || n>=32) return;
        pressed=0;
        process_sdl_joy_button(primary_instance,n,ev->type==SDL_EVENT_JOYSTICK_BUTTON_DOWN);
        source(n,pressed,inhibit);
        break;
    }
    case SDL_EVENT_JOYSTICK_HAT_MOTION: {
        if (ev->jhat.which!=primary_instance || ev->jhat.hat) return;
        int v=ev->jhat.value;
        pressed=0;
        apply_dir_pair(mux_input_dpad_up,mux_input_dpad_down,!!(v&SDL_HAT_DOWN)-!!(v&SDL_HAT_UP));
        apply_dir_pair(mux_input_dpad_left,mux_input_dpad_right,!!(v&SDL_HAT_RIGHT)-!!(v&SDL_HAT_LEFT));
        source(36,pressed,inhibit);
        break;
    }
    case SDL_EVENT_JOYSTICK_AXIS_MOTION: {
        int n=ev->jaxis.axis, v=ev->jaxis.value;
        if (ev->jaxis.which!=primary_instance || (n!=0 && n!=1 && n!=3)) return;
        if (!stick_axis_moved(v,axes[n]) && !(locked&BIT(32+n))) return;
        axes[n]=v;
        if (n==0) raw_ls_x=v;
        if (n==1) raw_ls_y=v;
        if (n==3) raw_rs_y=v;
        axis_map_entry m=n==3?(axis_map_entry){mux_input_rs_up,mux_input_rs_down}:
            n?(axis_map_entry){mux_input_dpad_up,mux_input_dpad_down}:
              (axis_map_entry){mux_input_dpad_left,mux_input_dpad_right};
        pressed=0;
        apply_axis_motion(m,v);
        if (!pressed && axis_magnitude(v)>9000) pressed=sources[32+n];
        source(32+n,pressed,inhibit || !(opts->nav & (n==3?NAV_RIGHT_STICK:NAV_LEFT_STICK)));
        break;
    }
    default: return;
    }
    // An SDL poll can contain both edges of a tap. Dispatch the transitions
    // before polling again, then do the ordinary upstream repeat pass once.
    if (pressed!=held && !inhibit) {
        tick=input_activity_tick=mux_clock();
        update_hold_modifier(opts);
        handle_inputs(opts);
        handle_combos(opts);
        held=pressed;
    }
}
#include "task.inc"
API int frontend(int id,const Driver *ops,int capture) {
    if (driver.idle || id<0 || !ops) return -1;
    driver=*ops;
    primary_instance=id;
    config.settings.advanced.perf_counters=capture;
    options=(mux_input_options){.input_handler=collect,.idle_handler=idle,.hold_disabled=1};
    mux_input_task(&options);
    driver=(Driver){0};
    return disconnected;
}
API double metric(int stage,int field) {
    if (stage<0 || stage>=fe_perf_stage_count) return -1;
    fe_perf_series *s=&series[stage];
    return field==0?s->count:field==1?mean(s):field==2?percentile(s,95):peak(s);
}

API int navigate(int index,int count,int delta,uint64_t disabled) {
    if (count<1 || count>64 || index<0 || index>=count) return -1;
    mux_item_t *root=mux_box_new(NULL);
    mux_focus_list_t *list=mux_focus_list_new();
    for (int i=0;i<count;i++) {
        mux_item_t *child=mux_box_new(root);
        if (disabled&BIT(i)) mux_set_state(child,MUX_DISABLED);
        mux_focus_list_add(list,child);
    }
    mux_focus(mux_get_child(root,index));
    if (delta>0) mux_focus_next(list);
    if (delta<0) mux_focus_previous(list);
    int selected=list->focus;
    mux_focus_list_free(list);
    mux_remove(root);
    return selected;
}

#include "common/ui/grid.h"
static int ui_count_static,current_item_index;
static mux_item_t *ui_pnl_grid;
#include "spatial.inc"
API int spatial(int index,int count,const int *boxes,int dx,int dy) {
    if (count<1 || count>64 || index<0 || index>=count) return -1;
    ui_pnl_grid=mux_box_new(NULL);
    current_item_index=index;
    for(int i=0;i<count;i++,boxes+=4) {
        mux_item_t *panel=mux_box_new(ui_pnl_grid);
        mux_set_position(panel,boxes[0],boxes[1]);
        mux_set_size(panel,boxes[2],boxes[3]);
        mux_set_data(panel,(void *)(uintptr_t)i);
    }
    mux_layout_now(ui_pnl_grid);
    int next=grid_spatial_target(dx,dy);
    mux_remove(ui_pnl_grid);
    ui_pnl_grid=NULL;
    return next<0 ? index : next;
}
#include "grid.inc"
#include "list.inc"
#include "row.inc"
API int wrap(int index,int count) {
    ui_count_static=count;
    return list_nav_wrap_index(index);
}
API int row(int index,int count,int columns,int down) {
    if (count<=0 || columns<=0 || columns>64 || index<0 || index>=count) return 0;
    current_item_index=index;
    init_grid_info(count,columns);
    int delta=down?grid_row_right_steps(count):-grid_row_left_steps();
    return wrap(index+delta,count);
}

#include "blink.inc"
static mux_item_t *wifi;
API void connecting(int active) {
    if (active && !motion_timer) motion_init();
    if (!wifi && active) wifi=mux_box_new(NULL);
    if (motion_timer && wifi) set_glyph_blink(&network_blink,wifi,!!active,0,0);
}
API int wifi_alpha(void) { return wifi?mux_get_look_alpha(wifi,MUX_BODY):MUX_ALPHA_FULL; }
