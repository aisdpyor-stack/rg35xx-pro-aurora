// Aurora adapter for MustardOS mux/src/clock.c. See NOTICE.
#pragma once
#include "upstream/mux/src/core.h"
#include <time.h>
#ifdef _WIN32
// MinGW does not supply the same monotonic clock on every distribution.
__declspec(dllimport) unsigned long long __stdcall GetTickCount64(void);
static int host_clock(int unused, struct timespec *t) {
    uint64_t ms = GetTickCount64();
    t->tv_sec = ms / 1000;
    t->tv_nsec = (ms % 1000)*1000000;
    return 0;
}
#define clock_gettime host_clock
#ifndef CLOCK_MONOTONIC
#define CLOCK_MONOTONIC 1
#endif
#endif
