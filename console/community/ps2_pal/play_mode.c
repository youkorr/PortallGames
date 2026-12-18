// SPDX-License-Identifier: MIT
// PortallGames. A libretro shim only for Play! on x86_64.
// When Play! switches from 448 to 512 lines after GL setup, it may still draw
// into the original viewport. Ask it to recompute that viewport on retro_run.
// Do not crop a screenshot or force an aspect ratio in the frontend.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void (*video_fn)(const void *,unsigned,unsigned,size_t);
typedef bool (*env_fn)(unsigned,void *);
struct retro_variable { const char *key, *value; };
enum { GET_VARIABLE=15, GET_VARIABLE_UPDATE=17 };
enum { IDLE, REFRESH, RESTORE };
static env_fn frontend;
static video_fn present;
static unsigned previous, phase;

static bool environment(unsigned cmd, void *data) {
    bool ok = frontend(cmd, data);
    if (!data || phase == IDLE) return ok;
    if (cmd == GET_VARIABLE_UPDATE) {
        *(bool *)data = true;
        return true;
    }
    if (cmd == GET_VARIABLE && ok) {
        struct retro_variable *var = data;
        if (var->key && var->value && !strcmp(var->key,"play_presentation_mode")) {
            // A changed option triggers Play!'s UpdatePresentation(). Only change
            // the answer to this read, then re-read the real setting next frame.
            if (phase == REFRESH) {
                var->value = !strcmp(var->value,"Fill Screen") ? "Fit Screen" : "Fill Screen";
                phase = RESTORE;
            } else {
                phase = IDLE;
            }
        }
    }
    return ok;
}

static void video(const void *frame, unsigned w, unsigned h, size_t pitch) {
    if (frame && w && h) {
        const unsigned scale = w / 640;
        unsigned lines = (scale && scale <= 8 && w == 640*scale && h % scale == 0) ? h / scale : 0;
        if (lines != previous && (lines == 512 || previous == 512)) {
            fprintf(stderr, "[PG-PS2] Play! %ux%u viewport refresh\n",w,h);
            phase = REFRESH;
        }
        previous = lines;
    }
    present(frame,w,h,pitch);
}

void retro_set_environment(env_fn cb) {
    void (*next)(env_fn) = dlsym(RTLD_NEXT, "retro_set_environment");
    if (!next) abort();
    frontend = cb;
    previous = phase = 0;
    next(environment);
}

void retro_set_video_refresh(video_fn cb) {
    void (*next)(video_fn) = dlsym(RTLD_NEXT, "retro_set_video_refresh");
    if (!next) abort();
    present = cb;
    next(video);
}
