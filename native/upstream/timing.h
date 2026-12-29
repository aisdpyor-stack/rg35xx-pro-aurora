// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/base/options.h:23-23
#define IFU(p) ((size_t) (uintptr_t) (p))

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/base/options.h:41-41
#define IDLE_MS 16                     // ~60 FPS

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/base/options.h:44-48
#define TIMER_BATTERY       4096
#define TIMER_STATUS        1024
#define TIMER_IDLE          512
#define TIMER_REFRESH       IDLE_MS
#define TIMER_REFRESH_QUIET 100
