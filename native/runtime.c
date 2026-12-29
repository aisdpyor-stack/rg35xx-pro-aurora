// SPDX-License-Identifier: GPL-3.0-only
// H700 bindings for MustardOS/frontend. Extracted code is in runtime.inc.
#include <ctype.h>
#include <stdint.h>
#include <linux/input.h>
#include <fcntl.h>
#include <poll.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#define API __attribute__((visibility("default")))

typedef enum { mux_input_vol_up, mux_input_vol_down, mux_input_menu } mux_input_type;
typedef enum { mux_input_press, mux_input_hold, mux_input_release } mux_input_action;
typedef struct {
    uint64_t type_mask, negate_mask;
    int step, is_sequence, handle_hold;
} combo_config;
#define SAFE_BIT(t) (1ULL<<(t))
static combo_config combo[] = {{5,0,2,0,1},{6,0,-2,0,1},{1,0,1,0,1},{2,0,-1,0,1}};
static const int combo_count=4;
static int menu, used, count, enabled, dropped;
static int commands[64];
static int mux_input_pressed(int key) {return key==mux_input_menu && menu;}
static int mux_input_pressed_any(uint64_t mask) {return 0;}
static void run_combo_action(combo_config *c, mux_input_action a) {
    if (menu) used=1;
    if (enabled && count<64) commands[count++]=c->step;
}
static uint32_t mux_input_tick(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint32_t)(t.tv_sec*1000ULL+t.tv_nsec/1000000);
}
static const struct {struct {int vol_key_up,vol_key_down;} board;} device={{0,0}};
static int capacity, charging, threshold, edge;
static int battery_is_charging(void){return charging;}
static int battery_get_capacity(void){return capacity;}
static void set_low_led(const char *s){edge=*s=='1'?1:-1;}
#include "runtime.inc"

API int rt_clock(int fd) {
    int clock_id=CLOCK_MONOTONIC;
    return ioctl(fd, EVIOCSCLOCKID, &clock_id);
}
// Keep the power-state reader separate from muaudio's differently typed helper.
#define read_text power_read_text
#include "upstream/power.inc"
#undef read_text
API int rt_suspend_capable(void) {
    char state[16];
    return resolve_kernel_state("mem",state,sizeof state)==0;
}
static int jack_fd=-1;
API void rt_release(void) {
    if (jack_fd>=0) close(jack_fd);
    jack_fd=-1;
}
API int rt_jack(void) {
    // Prefer the labelled internal jack over unrelated external gamepads.
    int value=read_jack(jack_source_for("debug",&jack_fd),jack_fd);
    if (value>=0) return value;
    if (jack_fd<0 && jack_source_for("input",&jack_fd)==jack_none) return -1;
    value=read_jack(jack_input,jack_fd);
    if (value<0) rt_release();
    return value;
}
API int rt_poll_ms(void) {return JACK_POLL_MS;}
API void rt_watch(void) {signal(SIGCONT,handle_resume);}
API int rt_resume(int wake) {
    if (wake) handle_resume(SIGCONT);
    if (!resumed) return 0;
    resumed=0;
    rt_release();
    low_battery_active=0;
    return 1;
}
API int rt_battery(int pct,int power,int limit){
    if (pct<0 || pct>100 || power<0 || limit<0 || limit>100) return 0;
    capacity=pct; charging=power; threshold=limit; edge=0;
    check_low_battery();
    return edge;
}
API void rt_reset(void) {
    raw_vol_up_pressed=raw_vol_down_pressed=menu=used=dropped=0;
    raw_vol_up_next_repeat=raw_vol_down_next_repeat=0;
}
API int rt_keys(int fd,int allow,int *out){
    enabled=allow;
    count=0;
    vol_pfd.fd=fd;
    if (poll(&vol_pfd,1,0)<0 || (vol_pfd.revents&(POLLERR|POLLHUP|POLLNVAL))) return -1;
    global_tick=mux_input_tick();
    handle_raw_volume();
    if (!allow) { rt_reset();return 0; }
    if (!dropped) {
#include "repeat.inc"
    }
    memcpy(out,commands,count*sizeof(int));
    return count;
}
