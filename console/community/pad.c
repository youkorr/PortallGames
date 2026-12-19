// SPDX-License-Identifier: MIT
// PortallGames. A libretro input adapter, linked to exactly one core per build.
// The ELF dependency supplies all other entry points, including retro_run.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

typedef void (*poll_cb)(void);
typedef int16_t (*state_cb)(unsigned, unsigned, unsigned, unsigned);
static poll_cb upstream_poll;
static state_cb upstream_state;
static int fd = -1;

#ifdef PG_VITA_OPTIONS_V1
// RetroArch 1.20 aborts when Vita3K registers V2_INTL options again after
// reading the title metadata. Negotiate V1 so the core can still refresh the
// option list. This concerns the options interface, not the Libretro ABI.
#include <stdbool.h>
#include <stdio.h>
typedef bool (*env_cb)(unsigned, void *);
static env_cb frontend;
enum { GET_CORE_OPTIONS_VERSION = 52 };

static bool vita_environment(unsigned cmd, void *data) {
    bool ok = frontend(cmd, data);
    if (ok && cmd == GET_CORE_OPTIONS_VERSION && data && *(unsigned *)data > 1) {
        static bool logged;
        *(unsigned *)data = 1;
        if (!logged) {
            fputs("PG Vita3K • interface options v1\n", stderr);
            logged = true;
        }
    }
    return ok;
}

void retro_set_environment(env_cb cb) {
    void (*next)(env_cb) = dlsym(RTLD_NEXT, "retro_set_environment");
    if (!next) abort();
    frontend = cb;
    next(cb ? vita_environment : NULL);
}
#endif

// Direct copy of the PG2 little-endian J payload on x86-64.
struct pad {
    uint32_t buttons;
    int16_t axes[4];
    uint16_t triggers[2];
};
_Static_assert(sizeof(struct pad) == 16, "PG2 pad layout");
static struct pad pads[4];

static void poll_pad(void) {
    if (upstream_poll) upstream_poll();
    if (fd >= 0 && pread(fd, pads, sizeof pads, 0) != sizeof pads)
        for (int i=0; i<4; i++) pads[i] = (struct pad){0};
}

static int16_t pad_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    if (fd >= 0 && port < 4) {
        const struct pad last = pads[port];
        // RETRO_DEVICE_JOYPAD, in RetroPad order B Y Select Start U D L R A X ...
        static const uint8_t bits[] = {0, 2, 8, 9, 16, 17, 18, 19, 1, 3, 4, 5, 6, 7, 10, 11};
        if ((device & 255) == 1 && index == 0) {
            if (id < 16) return (last.buttons >> bits[id]) & 1;
            if (id == 256) { // RETRO_DEVICE_ID_JOYPAD_MASK
                uint16_t mask = 0;
                for (unsigned i = 0; i < 16; ++i)
                    mask |= ((last.buttons >> bits[i]) & 1) << i;
                return (int16_t)mask;
            }
        }
        // RETRO_DEVICE_ANALOG. Libretro expects signed axes and positive triggers.
        if ((device & 255) == 5) {
            if (index < 2 && id < 2) {
                int16_t v = last.axes[2*index + id];
                return v == INT16_MIN ? -32767 : v;
            }
            if (index == 2 && id < 16) {
                if ((id == 12 || id == 13) && last.triggers[id-12])
                    return last.triggers[id-12] >> 1;
                return ((last.buttons >> bits[id]) & 1) ? 32767 : 0;
            }
        }
    }
    return upstream_state ? upstream_state(port, device, index, id) : 0;
}

void retro_set_input_poll(poll_cb cb) {
    void (*next)(poll_cb) = dlsym(RTLD_NEXT, "retro_set_input_poll");
    if (!next) abort();
    const char *s = getenv("PG_PAD_FD");
    fd = s && atoi(s) >= 3 ? atoi(s) : -1;
    upstream_poll = cb;
    next(poll_pad);
}

void retro_set_input_state(state_cb cb) {
    void (*next)(state_cb) = dlsym(RTLD_NEXT, "retro_set_input_state");
    if (!next) abort();
    upstream_state = cb;
    next(pad_state);
}
