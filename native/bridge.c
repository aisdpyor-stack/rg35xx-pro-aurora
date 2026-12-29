// SPDX-License-Identifier: GPL-3.0-only
// Aurora 2026-12-29. Single SDL event thread. Includes verified upstream code.
#define _GNU_SOURCE
#include <errno.h>
#include <ctype.h>
#include <signal.h>
#include <stdio.h>
#include "upstream/clock.c"
#include "upstream/common/config/config_value.c"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

#include "board.h"
API int cooldown(void) { return INPUT_COOLDOWN; }
#define A_SIZE(a) (sizeof(a)/sizeof(*(a)))
static const char *capacity_path,*gauge_status;
static int64_t counter,total;
static int battery_get_capacity(void);
#include "battery.inc"
static int battery_get_capacity(void) { return battery_percent_valid?battery_percent:-1; }
API int gauge(const char *capacity,const char *status,int64_t charge,int64_t full) {
    capacity_path=capacity;
    gauge_status=status;
    counter=charge;
    total=full;
    battery_update();
    capacity_path=gauge_status=NULL;
    if (!battery_percent_valid) battery_reset();
    return battery_get_capacity();
}
API int low(int level, int threshold) {
    int saved=battery_percent, valid=battery_percent_valid;
    battery_percent_valid=1;
    battery_percent=level;
    config.settings.power.low_battery=threshold;
    int result=battery_is_low();
    battery_percent=saved;
    battery_percent_valid=valid;
    return result;
}
API int bounded(const char *s,int fallback,int low,int high) {
    return config_i16_value(s,fallback,1,low,high);
}
static int offset,changed;
static void move(void *item,int32_t x) { offset=x; changed=1; }
API void slide(int start) {
    if (!motion_timer) motion_init();
    if (!motion_timer) return;
    mux_motion_stop(&offset,move);
    offset=0;
    if (start) mux_motion_start(&(mux_motion_t){.target=&offset,.apply=move,.from=start,.time=250,.curve=mux_curve_out});
}
// Whole-pixel movement at each LCD refresh without a quantised easing tail.
API void tab_slide(int start) {
    slide(0);
    if (start && motion_timer) mux_motion_start(&(mux_motion_t){.target=&offset,.apply=move,.from=start,.time=250,.curve=mux_curve_even});
}
API int repaint(void) { return changed || !mux_motion_count(); }
API int frame(void) {
    if (!driver.idle) mux_run_timers();
    changed=0;
    return offset;
}
API int running(void) { return mux_motion_find(&offset,move)!=NULL; }

#ifdef _WIN32
#include "host.h"
#else
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/ioctl.h>
#include <linux/input.h>
#include "upstream/linux.inc"
API int open_power(void) {
    char path[64], name[128];
    return find_power_device("axp2202-pek",path,sizeof path,name,sizeof name);
}
API int persist(const char *path, const char *data) { return atomic_write_file(path,data,1); }
#endif
#include "upstream/wait.inc"
API int arm_ms(void) { return ARM_DELAY_MILLISECONDS; }
API int power_wait(int fd, int drain) {
    if (drain) { drain_events(fd); return suspend_timeout; }
    errno=0;
    return wait_for_power_key(fd,0,NULL,0);
}
