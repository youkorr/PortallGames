// SPDX-License-Identifier: MIT
// Original VitaSDK test pattern. No game content, input, network or filesystem I/O.
#include <psp2/display.h>
#include <psp2/kernel/sysmem.h>
#include <stdint.h>

int main(void) {
    void *base = 0;
    SceUID block = sceKernelAllocMemBlock("Chart", SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW,
                                          2*1024*1024, 0);
    if (block < 0 || sceKernelGetMemBlockBase(block, &base) < 0) return 1;
    SceDisplayFrameBuf fb = {.size = sizeof(fb), .base=base, .pitch=960,
        .pixelformat=SCE_DISPLAY_PIXELFORMAT_A8B8G8R8, .width=960, .height=544};
    const uint32_t cols[3] = {0xff0000ff, 0xff00ff00, 0xffff0000};
    uint32_t *p = base;
    for (unsigned y=0; y<544; y++)
        for (unsigned x=0; x<960; x++)
            p[y*960+x] = cols[x/320];
    for (;;) {
        sceDisplaySetFrameBuf(&fb, SCE_DISPLAY_SETBUF_NEXTFRAME);
        sceDisplayWaitVblankStart();
    }
}
