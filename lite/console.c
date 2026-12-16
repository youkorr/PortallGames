// GPL-2.0-or-later. Reuse Gil Tal's DRM buffers inside the SDL2 software backend.
#define main menu_main
#include "launcher.c"
#undef main
#include <dlfcn.h>
static int keyboard=-1;
static Uint8 keys[SDL_NUM_SCANCODES];
static int ready;
static void poll_keys(void){
    static const unsigned short map[KEY_MAX+1]={
        [KEY_LEFT]=SDL_SCANCODE_LEFT,[KEY_RIGHT]=SDL_SCANCODE_RIGHT,
        [KEY_UP]=SDL_SCANCODE_UP,[KEY_DOWN]=SDL_SCANCODE_DOWN,
        [KEY_X]=SDL_SCANCODE_X,[KEY_Z]=SDL_SCANCODE_Z,
        [KEY_ENTER]=SDL_SCANCODE_RETURN,[KEY_RIGHTSHIFT]=SDL_SCANCODE_RSHIFT,
        [KEY_ESC]=SDL_SCANCODE_ESCAPE};
    struct input_event ev;
    while(read(keyboard,&ev,sizeof ev)==sizeof ev){
        if(ev.type!=EV_KEY||ev.code>KEY_MAX||!map[ev.code])continue;
        int sc=map[ev.code];
        keys[sc]=!!ev.value;
        if(ev.code==KEY_ESC && ev.value==1){
            SDL_Event e={.type=SDL_QUIT};
            SDL_PushEvent(&e);
        }
    }
}
const Uint8 *SDL_GetKeyboardState(int *n){
    if(n)*n=SDL_NUM_SCANCODES;
    return keys;
}
SDL_Renderer *SDL_CreateRenderer(SDL_Window *w,int i,Uint32 flags){
    typeof(&SDL_CreateRenderer) create=dlsym(RTLD_NEXT,"SDL_CreateRenderer");
    if(!ready){
        if(!create||drm_init()<0)return NULL;
        keyboard=open("/dev/input/event0",O_RDONLY|O_NONBLOCK);
        if(keyboard<0)return NULL;
        ready=1;
    }
    SDL_SetWindowFullscreen(w,0);
    SDL_SetWindowSize(w,SCREEN_WIDTH,SCREEN_HEIGHT);
    return create(w,-1,SDL_RENDERER_SOFTWARE);
}
void SDL_RenderPresent(SDL_Renderer *r){
    int w,h;
    poll_keys();
    if(SDL_GetRendererOutputSize(r,&w,&h)||w!=SCREEN_WIDTH||h!=SCREEN_HEIGHT)return;
    if(!SDL_RenderReadPixels(r,NULL,SDL_PIXELFORMAT_ARGB8888,drm_backbuffer(),SCREEN_STRIDE))
        drm_flip();
}
