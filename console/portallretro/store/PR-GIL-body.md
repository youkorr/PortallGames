**Community app:** `community/portallretro/` (update, 1.1.0 → 1.1.5)

- [x] The folder holds the `.papp` (or `url`, `sha256`, `size` in `app.json`), `icon.png` and `app.json`
- [x] `python tools/community.py` passes
- [x] I tried the app on a board (which one?): Waveshare ESP32-P4-WIFI6-Touch-LCD-7B and M5Stack Tab5
- [x] I wrote it, or I may share it; the licence is in `app.json`
- [x] If it is built on GPL code, its source is published and linked in `source` (it is not built on GPL code; the source is linked all the same)
- [x] An update has a higher version than the one it replaces

**What changes**

- **No more pauses when the Wi-Fi loses a few packets.** Each picture is answered by the board; a lost answer held back all that followed it, and the game stood still for one second or more. The answers and the gamepad now go by UDP, each datagram repeating the last ones. This needs the server 1.3; with an older server, or a network that blocks UDP, the app answers by TCP as before.
- **The game no longer ends by itself**: 1.1.0 closed the session when an answer waited for more than 0.2 s, and could wrongly believe that the server had been silent for 30 s.
- **M5Stack Tab5**: pictures are decoded straight into the panel's framebuffers when the launcher offers it (DISP v6).

**Tested**

- Played on a Waveshare 7B and on a Tab5, both with test builds of the launcher (0.52.0 and 0.52.1 with changes of mine), not with the released 0.52.1.
- 800×480, 480×320 and a launcher without panel surfaces: the same app source on a PC, against the real server. **Not run on those boards.**
- On the PC, with everything the board sends lost for 0.4 s: the longest wait between two pictures is about 0.4 s, where 1.1.4 stood still for about 2 s.

Nothing else in the repository changes. The app still includes no game, BIOS, key or game licence, and does nothing without the user's own server ([guide](https://github.com/youkorr/PortallGames/blob/claude/eloquent-wright-8rxrli/console/portallretro/INSTALL.md)).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01TUymkKUisR6ULg2D425VJu
