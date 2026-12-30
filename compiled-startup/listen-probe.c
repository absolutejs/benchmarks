// Local Linux measurement only. Record the successful TCP bind and listen
// timestamps before writing any observations to the harness.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static long long loaded, bound;
static int server = -1;
static int port;
static int (*real_bind)(int, const struct sockaddr *, socklen_t);
static int (*real_listen)(int, int);

static long long now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

__attribute__((constructor)) static void init(void) {
    loaded = now();
    real_bind = dlsym(RTLD_NEXT, "bind");
    real_listen = dlsym(RTLD_NEXT, "listen");
    const char *value = getenv("PORT");
    port = value ? atoi(value) : 0;
}

int bind(int fd, const struct sockaddr *address, socklen_t size) {
    if (!real_bind) real_bind = dlsym(RTLD_NEXT, "bind");
    int status = real_bind(fd, address, size);
    int saved = errno;
    if (status == 0 && port && address &&
        ((address->sa_family == AF_INET && ntohs(((const struct sockaddr_in *)address)->sin_port) == port) ||
         (address->sa_family == AF_INET6 && ntohs(((const struct sockaddr_in6 *)address)->sin6_port) == port))) {
        server = fd;
        bound = now();
    }
    errno = saved;
    return status;
}

int listen(int fd, int backlog) {
    if (!real_listen) real_listen = dlsym(RTLD_NEXT, "listen");
    int status = real_listen(fd, backlog);
    int saved = errno;
    if (status == 0 && fd == server) {
        long long listening = now();
        dprintf(STDERR_FILENO, "CRM_PHASE %lld %lld %lld\n", loaded, bound, listening);
    }
    errno = saved;
    return status;
}
