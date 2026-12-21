**Community app:** `community/portallretro/`

- [x] The folder holds the `.papp` (or `url`, `sha256`, `size` in `app.json`), `icon.png` and `app.json`
- [x] `python tools/community.py` passes
- [x] I tried the app on a board (which one?): my ESP32-P4 board with P4 Launcher, against the PortallRetro server on Unraid (Intel UHD 770): the menu and the Comète demo run
- [x] I wrote it, or I may share it; the licence is in `app.json`
- [x] If it is built on GPL code, its source is published and linked in `source` (the client is not built on GPL code; `source` links the server and its sources)
- [x] An update has a higher version than the one it replaces (new app, 1.0.0)

What the app does, and how to use it:

Adds `community/portallretro/`: **PortallRetro 1.0.0**, id `youkorr.portallretro`, category `games`, MIT.

**What it is.** A Wi-Fi client. The games run in RetroArch on a PortallRetro Docker container on the user's own x86-64 Linux machine with Docker (Unraid, Proxmox VM or LXC, Debian, Ubuntu...) on the local network. The P4 receives video and sound and sends the pad and touch input. The app shows an eight-character screen ID; the user types it in the server's Unraid form (or its .env file on other Docker hosts).

**Server and setup guide:** https://github.com/youkorr/PortallGames/tree/claude/eloquent-wright-8rxrli/console/portallretro

**Legal position**
- The app and the server include **no game, BIOS, firmware, key or game licence**. The only bundled game is an original demo (Comète).
- Users must provide their own files, obtained legally: dumps of their own cartridges, discs and console BIOS, or DRM-free purchases. The app, the server notice and the README say that copies downloaded from third-party sites are not a legal source and that circumventing technical protection measures is regulated.
- Emulators that need encrypted firmware or per-game licences (PS Vita, Xbox, Xbox 360) were removed on purpose.
- Cores with non-commercial licences (Genesis Plus GX, FBNeo, PicoDrive, Snes9x) were replaced by GPL, MIT or BSD cores (ClownMDEmu, Gearsystem, MAME, ...). The server ships a licence table and installs the cores from the official libretro buildbot. The source of every core is public.
- The client is my own code, built with the papp-sdk. MIT licence.

**Checks**
- `python tools/community.py` → `ok community/portallretro (PortallRetro 1.0.0, id youkorr.portallretro, by youkorr)`
- `.papp` is 113 KB, icon 88×88.

**Network.** Use on a trusted local network only. No port should be forwarded to the Internet.

