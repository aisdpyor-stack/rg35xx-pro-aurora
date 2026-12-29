// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:27-28
#define ARM_DELAY_MILLISECONDS           350
#define CHARGER_POLL_MILLISECONDS        500

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:37-42
enum suspend_result {
    suspend_wake = 0,
    suspend_error = 1,
    suspend_timeout = 2,
    suspend_unplugged = 3,
};

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:88-88
static volatile sig_atomic_t stop_requested = 0;

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:311-359
static int
wait_for_power_key(const int descriptor, const int timeout_milliseconds, const char *charger_path, const int lid_wake) {
    struct pollfd input = {
        .fd = descriptor,
        .events = POLLIN,
    };

    int remaining = timeout_milliseconds;
    struct timespec started = {0};
    if (remaining >= 0) clock_gettime(CLOCK_BOOTTIME, &started);

    for (;;) {
        if (stop_requested) {
            errno = EINTR;
            return suspend_error;
        }

        if (charger_disconnected(charger_path)) return suspend_unplugged;

        int wait = remaining;
        if (charger_path && (wait < 0 || wait > CHARGER_POLL_MILLISECONDS)) wait = CHARGER_POLL_MILLISECONDS;

        const int result = poll(&input, 1, wait);
        if (result == 0 && !charger_path) return suspend_timeout;
        if (result < 0) {
            if (errno == EINTR && !stop_requested) continue;
            return suspend_error;
        }

        if (result > 0) {
            if ((input.revents & (POLLERR | POLLHUP | POLLNVAL)) != 0) return suspend_error;

            struct input_event event;
            while (read(descriptor, &event, sizeof(event)) == (ssize_t) sizeof(event)) {
                if (event.type == EV_KEY && event.code == KEY_POWER && event.value == 1) return suspend_wake;
                if (lid_wake && event.type == EV_KEY && event.code == KEY_DELETE && event.value == 1) {
                    return suspend_wake;
                }
            }
            if (errno != EAGAIN && errno != EWOULDBLOCK) return suspend_error;
        }

        if (timeout_milliseconds >= 0) {
            const long long elapsed = milliseconds_since(&started);
            if (elapsed >= timeout_milliseconds) return suspend_timeout;
            remaining = timeout_milliseconds - (int) elapsed;
        }
    }
}
