**Community app:** `community/portallretro/`

- [x] The folder holds the `.papp` (or `url`, `sha256`, `size` in `app.json`), `icon.png` and `app.json`
- [x] `python tools/community.py` passes
- [ ] I tried the app on a board (which one?): Waveshare ESP32-P4-WIFI6-Touch-LCD-7B
- [x] I wrote it, or I may share it; the licence is in `app.json`
- [x] If it is built on GPL code, its source is published and linked in `source` (it is not built on GPL code; the source is linked all the same)
- [x] An update has a higher version than the one it replaces (new app, 1.1.0)

What the app does, and how to use it:

**PortallRetro** streams retro games to the board over Wi-Fi. The app is the screen, sound, gamepad and touch; the games run in RetroArch on the user's own server, a Docker container for an x86-64 Linux machine (Unraid, Proxmox, Debian, Ubuntu…) of the same local network. **The app does nothing without that server**, and its Store description says so.

**Using it**
1. Install the app, open it, note the eight-character ID it shows.
2. Install the server: one script, described step by step in [INSTALL.md](https://github.com/youkorr/PortallGames/blob/claude/eloquent-wright-8rxrli/console/portallretro/INSTALL.md).
3. Type the ID into the server's form and start it. The menu appears on the board, with an original demo (Comète) to try.

**Boards**
- It only uses the launcher's interfaces (DISP, CODC's JPEG decoder, NET, INPT, AUDI, THRD) and takes the screen size from the launcher.
- Played on a Waveshare 7B, with a test build of the launcher.
- The other screen sizes (800×480, 1280×720, 480×320) and a launcher without that test build's display changes were tested with the unchanged app source on a PC, against the real server: connection, menu, game, disconnection, reconnection, HOME. **I have not run it on those boards**; reports are welcome.

**Legal position**
- No game, BIOS, firmware, key or game licence is included, in the app or in the server. Users provide their own files, obtained legally; the app's notice, the server and the guide say so.
- The server has no PS Vita, Xbox or Xbox 360 emulator, and no core with a non-commercial licence. The user's machine downloads the cores from Libretro and Debian; nothing is redistributed. [Licence table](https://github.com/youkorr/PortallGames/blob/claude/eloquent-wright-8rxrli/console/portallretro/LICENCES.md).
- The app is my own code, MIT.

Local network only: the guide says never to forward its ports to the Internet.
