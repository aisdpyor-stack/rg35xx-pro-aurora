// SPDX-License-Identifier: GPL-3.0-only
#include "core.h"
#include "exports.h"
#include <common/content/lookup.h>
#include <stdio.h>
#ifdef _WIN32
#define strcasecmp _stricmp
#endif

// The ROM list is user data. Bind the same tables as GEN_LOOKUP at runtime.
// Python owns the immutable UTF-8 pool, converted to lower case on both sides.
static const char *lookup_strings;
static const uint32_t (*lookup_entries)[2];
static uint32_t lookup_ranges[LOOKUP_TABLE_COUNT][2];
static const uint16_t *lookup_sorted;
#define strcasestr strstr
#include "lookup.inc"
#undef strcasestr
API void bind_index(const char *strings,const uint32_t (*entries)[2],
                    const uint32_t (*ranges)[2],const uint16_t *sorted) {
    lookup_strings=strings;
    lookup_entries=entries;
    lookup_sorted=sorted;
    memcpy(lookup_ranges,ranges,sizeof(lookup_ranges));
}
static void collect_row(const char *name,const char *value,void *mask) {
    ((unsigned char *)mask)[strtoul(name,NULL,10)]=1;
}
API void search_values(const char *term,unsigned char *result) {
    for (size_t i=0;i<LOOKUP_TABLE_COUNT;i++) r_lookup_multi_at(i,term,collect_row,result);
}
API const char *search_exact(const char *name) { return lookup(name); }

// Scan timers are owned solely by the SDL thread. D-Bus stays in the worker.
static int scan_ready,scan_result;
#include "scan.inc"
API int scan_state(int action) {
    if (action<0 || action==1) {
        cancel_scan();
        scan_result=scan_ready=0;
        if (action==1) create_network_items();
    }
    if (action==2 && scan_pending) {
        scan_ready=1;
        net_scan_poll_task(scan_poll_timer);
    }
    if (scan_pending && !scan_poll_timer) net_scan_poll_task(NULL);
    return scan_result;
}

// The sole connection worker passes NetworkManager's address and owner state.
// A successful response to ActivateConnection alone does not mean connected.
static int outer_space,owned,failed;
static const char *address;
static int read_ip(char *dest) { return snprintf(dest,64,"%s",address)>0; }
static int profile_is_active(void) { return owned; }
extern int ui_network_locked,connecting_phase;
static void show_connect_failure(int code) { failed=1;ui_network_locked=0;connecting_phase=0; }
#include "network.inc"
API int association(int start,int state,int owner,const char *ip) {
    owned=owner;
    address=owner?ip:"";
    if (start) {
        failed=0;
        reset_connect_state();
        net_connect_check(0);
    }
    if (state>=3) net_connect_check(1);
    else update_network_label();
    address=NULL;
    return failed?-1:ui_network_locked?0:1;
}
API int spaced(const char *text) {
    outer_space=0;
    warn_outer_space(text);
    return outer_space;
}
