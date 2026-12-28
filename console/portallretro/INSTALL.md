# Installing PortallRetro

PortallRetro has two halves: an **app** on your ESP32-P4 board, and a **server** (a Docker container) on a PC or
NAS of the same local network. The games run on the server; the board shows the picture, plays the sound and
sends the gamepad and touch.

**No games, BIOS, system software, keys or game licences are included.** Use your own, legally obtained files:
[legal notice](MENTIONS-LEGALES.md), [licences](LICENCES.md) (in French).

## What you need

- An ESP32-P4 board with [P4 Launcher](https://github.com/giltal/ESP32_P4_Launcher) 0.37 or later, joined to
  your Wi-Fi (or Ethernet where the board has it).
- A gamepad on the board (USB, or Bluetooth where the launcher supports it). Touch works for menus and simple games.
- An **x86-64 Linux** machine with Docker: Unraid, a Proxmox VM or LXC, Debian, Ubuntu… Allow 8 GB of free Docker
  space, 2 CPU cores and 2 GB of memory; PS2, GameCube, Wii and later consoles need a recent CPU, and an Intel GPU helps.
  Docker Desktop (Windows, macOS) and ARM machines (Raspberry Pi) do not work.

| Screen of the board | Boards of the launcher | Status |
|---|---|---|
| 1024×600 | Waveshare 7B, Guition 7", Elecrow | played on a Waveshare 7B |
| 800×480 | Guition 4.3" | app and server tested together on a PC, not yet on the board |
| 1280×720 | M5Stack Tab5 | played on a Tab5 |
| 480×320 | Waveshare 3.5" | app and server tested together on a PC, not yet on the board |

If you own one of these boards, please say how it runs in an
[issue](https://github.com/youkorr/PortallGames/issues).

## 1. The app

1. On the board: **Store → Community → PortallRetro → Install**.
2. Open it and note the **ID**, eight characters such as `1A2B3C4D`. Leave the app open.

## 2. The server on Unraid

1. **Shares → Add Share**: name `PortallRetro`, export private.
2. Open the Unraid terminal and run:

   ```bash
   cd /mnt/user/appdata
   ```

   ```bash
   curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh
   ```

   ```bash
   curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh.sha256
   ```

   ```bash
   sha256sum -c PortallRetro.sh.sha256 && bash PortallRetro.sh installer
   ```

   It downloads the emulators, builds the image, tests it, then creates the template. Several minutes.
3. **Docker → Add Container**, choose the template **PortallRetro**, type the app's ID into **Screen ID**, **Apply**.

The board shows the menu a few seconds later. Try **Comète**, the demo, with A.

## 2 bis. The server on Debian, Ubuntu, Proxmox or another Linux

Docker Engine and its compose plugin must be installed (`docker compose version` answers). On Proxmox, use a VM, or
an LXC with `nesting=1` and `keyctl=1`, on the LAN bridge (not behind NAT).

```bash
curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh
```

```bash
curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh.sha256
```

```bash
sha256sum -c PortallRetro.sh.sha256 && sudo bash PortallRetro.sh installer
```

Write the app's ID after `PG_SCREEN=`, save, and start:

```bash
sudo nano /opt/portallretro/.env
```

```bash
cd /opt/portallretro && sudo docker compose up -d
```

## 3. Your games

Copy your own games into the folder of their console, for example `roms/snes`: in the `PortallRetro` share on Unraid,
in `/opt/portallretro/roms` elsewhere (then `sudo chmod -R a+rX /opt/portallretro/roms`). In the menu, press **X** to
refresh. Which consoles take a BIOS of your own is in [LICENCES.md](LICENCES.md).

## 4. Playing

| | |
|---|---|
| A | play |
| Select | settings: language, controllers, video profile, covers, sound, animations |
| L + R, or a tap at the top right | pause, resume, quit the game |
| HOME, or Select + Start held | the launcher's own menu |

**Video profile** (settings): **Smooth** sends a smaller picture, enlarged by the board, and gives the highest rate:
start with it. **Native** has the size of the screen. **Sharp** is Native with PSP, PS1 and PS2 games drawn finer and the
pixels of older consoles smoothed.
**Picture format**: **Original** keeps the 4:3 picture of TV consoles, **Full screen** widens it to the whole panel.
Sound is experimental and off by default. With Bluetooth headphones on the board, Wi-Fi gets slower.

## If something is wrong

| What you see | What to do |
|---|---|
| The app stays on its ID screen | The ID in the server must be the one on the screen. Board and server must be on the same network (no guest Wi-Fi, no VLAN between them). A firewall on the server must let UDP 15062 in, for example `sudo ufw allow 15062/udp`. |
| `docker logs PortallRetro` repeats `Annonce introuvable` | Same causes: the server does not hear the board. |
| The picture is slow | Choose **Smooth**. Put the board nearer the access point. Bluetooth shares the radio. |
| The picture stops for a second or more | Use the server 1.3 and the app 1.1.5 or later: a weak Wi-Fi then no longer holds the game. If the Store still has an older app, copy [this one](../../downloads/PortallRetro-115-SD.zip) to the SD card. `docker logs PortallRetro` names the cause of each pause that is left (lines `Pause`). |
| A game does not start | Its folder and file type, then its BIOS if it needs one: `sudo bash PortallRetro.sh diagnostic`. |
| The installer says a core is not published, or a test failed | Nothing was changed. The emulators come straight from Libretro, which updates them every day: try again the next day. |
| PortallGames is installed too | Both use the same ports: run one at a time. |

## Update, go back, remove

- **Update:** download the script again, then `sudo bash PortallRetro.sh preparer`. It makes the new image next to the
  old one and prints how to switch, and how to switch back.
- **Remove:** delete the container and its template in Unraid, or `cd /opt/portallretro && sudo docker compose down`.
  Your games and saves stay.

Trusted local network only: never forward PortallRetro's ports to the Internet.
