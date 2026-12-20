**Marvel vs. Capcom 2 (43430007): guest stops flipping right after the boot animation, with either renderer and either CPU core**

**Core:** xemu libretro 0.8.136-53, commit e1cd18126
**Frontend:** RetroArch 1.20.0 (b2ceb50), Linux x86-64 (Debian 13 in Docker)
**GPU:** Intel UHD Graphics 770 (ADL-S GT1), Mesa 25.0.7
**System files:** mcpx_1.0.bin (MD5 d49c52a4102f6df7bcf8d0617ac475ed), Complex_4627v1.03.bin
**Game:** Marvel vs. Capcom 2 - New Age of Heroes. The Patch Manager reports `43430007 "MARVEL VS. CAPCOM2", regions 4, version 3`. Two different dumps behave the same way.

### Symptom

The short or full boot animation plays. The core then logs `Title ID 43430007`, and in the OpenGL run with System Aspect Ratio 4:3, `Aspect line (PM GPIO 0x16) written: 4`. After that the guest presents nothing:

```
last 300 runs: 35 guest frames; 286 new frames; ...   (boot animation)
last 300 runs: 0 guest frames; 300 new frames; ...    (every block after it, for over a minute)
last 300 runs: 0 flips, ...
```

There is no audio, the profiler overlay stays frozen on the last values of the boot animation, and the game cache image (X/Y/Z) stays empty at 589824 bytes. RetroArch keeps running; no error or warning appears in the log.

### Things tested, each with the same result

- `xemu_renderer` set to opengl and to vulkan (Vulkan with RetroArch's vulkan driver)
- `xemu_cpu_core` set to direct and to recompiler
- `xemu_cpu_boost` disabled
- `xemu_use_dsp` disabled
- `xemu_hard_fpu` disabled, with the short and with the full boot animation (`xemu_skip_boot_anim` enabled and disabled)
- `xemu_video_aspect` set to 4:3 and to 16:9
- A fresh bundled HDD (`No HDD: wrote the bundled one (xemu-dashboard)`), a freshly generated EEPROM and empty caches

### Controls on the same setup

- Zapper (Europe) runs in Vulkan: about 15 s of 0 guest frames while loading, then about 247 guest frames per 300 runs. It also runs in OpenGL.
- Xyanide (USA) runs in OpenGL.

The xemu compatibility page lists this title as playable on standalone xemu 0.8.111. Is this a known regression in the libretro build, or is there a log or trace option that would show what the guest waits on after the boot animation?
