DISP v6: an app that shows ready-made full-screen pictures can draw them straight into the panel's framebuffers. This is what the third framebuffer of https://github.com/giltal/ESP32_P4_Launcher/pull/150 is really good for, so this pull request contains that one and adds two commits.

**Why**

You wrote on #150 that a third buffer has to show a clear gain. Drawing the next picture earlier gives some; not copying it at all gives much more. A picture that comes from the network as a JPEG is decoded into the app's surface, then the PPA copies it 1:1 only to turn it as the panel is: 21 to 26 ms on a Waveshare 7B, 14 ms on a Tab5 after 17 ms of decoding.

**What changes**

- `papp_surface_cfg_t.flags` with `PAPP_SURF_PANEL`: `lock()` gives the app a framebuffer that is neither on the panel nor waiting for its flip, `present()` flips to it. No PPA copy.
- `papp_disp_info_t` says how to draw for it (`panel_rot`) and whether this board can (`caps`). A panel turned by a quarter has a bit of its own, because its surface is upright.
- The Tab5 gets three framebuffers as well (1.8 MB of PSRAM; the 7B's third one is in #150: 1.2 MB). Boards with two framebuffers do not change and answer `caps` 0.
- The fields were reserved and 0 until now. Apps built before v6 get the surfaces they always had, and an app that asks for a panel surface gets an ordinary one from an older launcher.
- The HOME menu, messages and the frame-rate box work over a panel surface: the launcher draws into the framebuffer the app does not have.

PortallRetro 1.1.5, already in the Store, uses it as soon as the launcher offers it.

**Tested**

- @@AFFICHAGE@@
- Earlier, Tab5 V1, PortallRetro in 1280x720 over Wi-Fi with sound, two test builds of 0.52.1 (both with the Ortho RX V6 receive path on): 27 pictures a second without this change; with it 46 for light pictures, 44 for medium ones and 37 for the heaviest.
- On a PC, the real `lx_comp.c` with a simulated 60 Hz panel, turned 0, 90, 180 and 270 degrees, with three and two framebuffers: no picture written while the panel reads it, none lost or shown twice, no copy on a panel surface, the HOME menu over it, 150 surfaces opened and closed. The ordinary surfaces do what they did.
- On a PC as well, the launcher's real HOME menu, pad and display code over an app that draws into the panel at 45 pictures a second, turned 90 and 180 degrees: the menu opens at the next picture and stays, Show FPS, B and Quit to home do what they say, and the game goes on afterwards.
- This branch alone builds for every board: [the four images](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
