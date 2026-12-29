// Windows test adapter. Simulate only poll/read. The wake predicate is upstream.
#define CLOCK_BOOTTIME CLOCK_MONOTONIC
#define POLLIN 1
#define POLLERR 2
#define POLLHUP 4
#define POLLNVAL 8
#define EV_KEY 1
#define KEY_POWER 116
#define KEY_DELETE 111
struct pollfd { int fd, events, revents; };
struct input_event { int type, code, value; };
static struct input_event events[512];
static int count, pos, fault;
API void inject(int type,int code,int value) {
    if (type < 0) { count=pos=0; fault=code; }
    else if (count < 512) events[count++]=(struct input_event){type,code,value};
}
static int poll(struct pollfd *f,int n,int wait) {
    f->revents=fault ? POLLHUP : pos<count ? POLLIN : 0;
    return !!f->revents;
}
static int read(int fd,struct input_event *e,size_t size) {
    if (pos<count) { *e=events[pos++]; return sizeof(*e); }
    errno=EAGAIN;
    return -1;
}
static void drain_events(int fd) { pos=count; }
static int charger_disconnected(const char *path) { return 0; }
static long long milliseconds_since(const struct timespec *t) { return 0; }
