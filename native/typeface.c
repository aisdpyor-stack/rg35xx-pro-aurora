#include <stddef.h>
// SPDX-License-Identifier: GPL-3.0-only
#include "exports.h"
#if defined(_WIN32)
#include <windows.h>
static void *resolve(void *h,const char *name){return h?(void *)GetProcAddress(h,name):NULL;}
#else
#include <dlfcn.h>
static void *resolve(void *h,const char *name){return h?dlsym(h,name):NULL;}
#endif
#include "font.inc"
