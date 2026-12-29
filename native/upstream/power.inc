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

// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:196-213
static int contains_word(const char *words, const char *wanted) {
    if (!wanted || !*wanted) return 0;

    const size_t wanted_length = strlen(wanted);
    for (const char *word = words; *word;) {
        while (*word && isspace((unsigned char) *word))
            word++;
        const char *end = word;
        while (*end && !isspace((unsigned char) *end))
            end++;

        if ((size_t) (end - word) == wanted_length && strncmp(word, wanted, wanted_length) == 0) return 1;
        word = end;
    }

    return 0;
}


// MustardOS/frontend 439c6fd5bebec4cac9ead1bc567233641d8541c4 module/mususpend.c:642-665
static int resolve_kernel_state(const char *requested, char *resolved, const size_t resolved_size) {
    char supported[256];
    if (read_text("/sys/power/state", supported, sizeof(supported)) < 0) return -1;

    const char *state = requested;
    if (strcmp(requested, "auto") == 0) {
        if (contains_word(supported, "mem")) {
            state = "mem";
        } else if (contains_word(supported, "freeze")) {
            state = "freeze";
        } else if (contains_word(supported, "standby")) {
            state = "standby";
        } else {
            errno = ENOTSUP;
            return -1;
        }
    } else if (!contains_word(supported, requested)) {
        errno = ENOTSUP;
        return -1;
    }

    if (snprintf(resolved, resolved_size, "%s", state) < 0) return -1;
    return 0;
}
