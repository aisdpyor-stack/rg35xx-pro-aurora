// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:20-20
#define MAX_EVENT_DEVICES                64

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:33-35
#define BITS_PER_LONG (sizeof(unsigned long) * 8U)
#define BIT_WORD(bit) ((bit) / BITS_PER_LONG)
#define BIT_MASK(bit) (1UL << ((bit) % BITS_PER_LONG))

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:101-124
static int read_text(const char *path, char *value, const size_t value_size) {
    if (!path || !value) {
        errno = EINVAL;
        return -1;
    }

    const int descriptor = open(path, O_RDONLY | O_CLOEXEC);
    if (descriptor < 0) return -1;

    ssize_t length;
    do {
        length = read(descriptor, value, value_size - 1);
    } while (length < 0 && errno == EINTR);

    const int saved_errno = errno;
    close(descriptor);
    errno = saved_errno;
    if (length < 0) return -1;

    value[length] = '\0';
    while (length > 0 && isspace((unsigned char) value[length - 1]))
        value[--length] = '\0';
    return 0;
}

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:229-274
static int event_has_power_key(const int descriptor) {
    unsigned long event_bits[BIT_WORD(EV_MAX) + 1] = {0};
    if (ioctl(descriptor, EVIOCGBIT(0, sizeof(event_bits)), event_bits) < 0) return 0;
    if ((event_bits[BIT_WORD(EV_KEY)] & BIT_MASK(EV_KEY)) == 0) return 0;

    unsigned long key_bits[BIT_WORD(KEY_MAX) + 1] = {0};
    if (ioctl(descriptor, EVIOCGBIT(EV_KEY, sizeof(key_bits)), key_bits) < 0) return 0;
    return (key_bits[BIT_WORD(KEY_POWER)] & BIT_MASK(KEY_POWER)) != 0;
}

static int find_power_device(
    const char *wanted_name, char *path, const size_t path_size, char *found_name, const size_t found_name_size
) {
    for (int index = 0; index < MAX_EVENT_DEVICES; ++index) {
        const int length = snprintf(path, path_size, "/dev/input/event%d", index);
        if (length < 0 || (size_t) length >= path_size) return -1;

        const int descriptor = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (descriptor < 0) continue;

        char name[128] = {0};
        const int named = ioctl(descriptor, EVIOCGNAME(sizeof(name)), name);
        const int name_matches = !wanted_name || (named >= 0 && strcmp(name, wanted_name) == 0);
        if (name_matches && event_has_power_key(descriptor)) {
            snprintf(found_name, found_name_size, "%s", name);
            return descriptor;
        }

        close(descriptor);
    }

    errno = ENODEV;
    return -1;
}

static void drain_events(const int descriptor) {
    struct input_event event;
    while (read(descriptor, &event, sizeof(event)) == (ssize_t) sizeof(event)) {
    }
}

static long long milliseconds_since(const struct timespec *started) {
    struct timespec current = {0};
    clock_gettime(CLOCK_BOOTTIME, &current);
    return (current.tv_sec - started->tv_sec) * 1000LL + (current.tv_nsec - started->tv_nsec) / 1000000LL;
}

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:297-309
static int charger_disconnected(const char *charger_path) {
    if (!charger_path) return 0;

    char value[16];
    if (read_text(charger_path, value, sizeof(value)) < 0) return 0;

    char *end = NULL;
    errno = 0;
    const long state = strtol(value, &end, 10);
    if (errno != 0 || end == value) return 0;

    return state == 0;
}

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/storage/file_rename.c:10-39
#define EXFAT_MAGIC 0x2011BAB0

int file_rename_at(const int directory, const char *source, const char *target) {
    struct stat info;
    struct statfs volume;
    char aside[PATH_MAX];

    if (fstatat(directory, target, &info, AT_SYMLINK_NOFOLLOW) != 0 || !S_ISREG(info.st_mode)
        || (directory == AT_FDCWD ? statfs(target, &volume) : fstatfs(directory, &volume)) != 0
        || (unsigned long) volume.f_type != EXFAT_MAGIC
        || snprintf(aside, sizeof(aside), "%s.replace-%ld", target, (long) getpid()) >= (int) sizeof(aside)) {
        return renameat(directory, source, directory, target);
    }

    if (renameat(directory, target, directory, aside) != 0) return renameat(directory, source, directory, target);

    if (renameat(directory, source, directory, target) != 0) {
        const int error = errno;
        renameat(directory, aside, directory, target);
        errno = error;
        return -1;
    }

    unlinkat(directory, aside, 0);
    return 0;
}

int file_rename(const char *source, const char *target) {
    return file_rename_at(AT_FDCWD, source, target);
}

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/config/var_store.c:17-17
#define MAX_LEN_SZ 4096

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 common/config/var_store.c:323-371
static int parent_dir_of(const char *path, char *out);

static int atomic_write_file(const char *path, const char *value, const int durable) {
    char tmp[PATH_MAX];
    const int n = snprintf(tmp, sizeof(tmp), "%s.tmp.%d", path, (int) getpid());
    if (n < 0 || (size_t) n >= sizeof(tmp)) return -1;

    unlink(tmp);
    const int fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0644);
    if (fd < 0) return -1;

    const size_t len = strlen(value);
    const ssize_t written = len ? write(fd, value, len) : 0;
    const int sync_error = durable && written >= 0 && (size_t) written == len ? fsync(fd) : 0;
    const int cerr = close(fd);

    if (written < 0 || (size_t) written != len || sync_error != 0 || cerr != 0) {
        unlink(tmp);
        return -1;
    }

    if (file_rename(tmp, path) != 0) {
        unlink(tmp);
        return -1;
    }

    if (!durable) return 0;

    char parent[PATH_MAX];
    if (parent_dir_of(path, parent) != 0) return -1;

    const int parent_fd = open(parent, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (parent_fd < 0) return -1;
    const int parent_error = fsync(parent_fd);
    const int parent_close_error = close(parent_fd);
    return parent_error == 0 && parent_close_error == 0 ? 0 : -1;
}

static int parent_dir_of(const char *path, char *out) {
    const char *slash = strrchr(path, '/');
    if (!slash) return -1;

    const size_t len = (size_t) (slash - path);
    if (len == 0 || len + 1 > MAX_LEN_SZ) return -1;

    memcpy(out, path, len);
    out[len] = '\0';
    return 0;
}
