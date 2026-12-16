// Copyright 2026 PortallGames contributors
/* GPL-2.0-or-later. Headless rendering test for Gil Tal's RetroArch-PI. */
#define main gil_main
#include "launcher.c"
#undef main
int main(void) {
    SDL_Init(0);
    theme_apply(0);
    if (gfx_init()<0) return 1;
    g_drm.fd=-1;
    for(int i=0;i<2;i++){
        g_drm.fb[i].pixels=calloc(SCREEN_WIDTH*SCREEN_HEIGHT,sizeof(pixel_t));
        if(!g_drm.fb[i].pixels) return 2;
    }
    menu_scan_systems();
    if(g_menu.count!=2) return 3;
    g_menu.selected=1;
    ui_draw();
    menu_scan_roms(1);
    if(g_menu.count!=1 || !strstr(g_menu.entries[0].name,"Comete")) return 4;
    ui_draw();
    SDL_Surface *s=SDL_CreateRGBSurfaceFrom(g_drm.fb[g_drm.front].pixels,
        SCREEN_WIDTH,SCREEN_HEIGHT,32,SCREEN_STRIDE,0xff0000,0xff00,0xff,0);
    if(!s || IMG_SavePNG(s,"preview.png")) return 5;
    puts("NES / Comete OK");
    return 0;
}
