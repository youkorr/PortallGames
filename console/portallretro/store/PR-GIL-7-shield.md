The NVIDIA SHIELD controller of 2017 (0955:7214) gets its Home and Back keys and its real button order, over USB and Bluetooth.

**What happens on 0.53.0**

The pad is read from its report descriptor, as any other. That one has nine buttons on the Button page, and Home and Back on the Consumer page (AC Home 0x223, AC Back 0x224), which `lx_hid_parse.c` does not read for pads. So the launcher never sees them, and Map controller cannot give them a role either:

- no HOME, so no menu over an app, and no Select, so no Select + Start instead of it: on a board without a button of its own, an app that has no exit cannot be left with this pad;
- the nine buttons are numbered the Android way (X is 4, L1 is 7, Start 12), so the default order mixes them up: A gives X, Start gives R3.

**What changes**

The pad is read by model, like the Sony, Nintendo and Wii ones: `lx_shield.h`, 47 lines, called from the USB and the Bluetooth side. Home is HOME, Back is Select, the NVIDIA button is MISC, and L2 / R2 are also buttons from half their travel. The positions are those of SDL's HIDAPI driver for this pad. Nothing changes for other pads.

Someone who already mapped this pad by hand has to press Reset to default once in Map controller, because the mapping was made for the old order.

**Tested**

- @@MANETTE@@
- The same decoder has been in my own test builds since 0.49, with this pad on a Waveshare 7B and a Tab5 V1, over Bluetooth and by cable.
- On a PC, the launcher's real pad, menu and display code with the pad's reports, and a descriptor rebuilt from what the Linux and SDL drivers say of it: on 0.53.0 HOME does nothing and eight of the nine buttons come out as another one, the ninth not at all; with this change every key is right and HOME opens the menu over a running app.
- `tests/host/shield_pad_test.c`: every key, the sticks, short and foreign reports.
- This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
