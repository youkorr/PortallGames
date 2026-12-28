"""One private virtual display and an anonymous file holding the latest pad state."""
import ctypes as C
import os
from pathlib import Path
import secrets
import select
import signal
import struct
import subprocess
import tempfile
import time

from PIL import ImageGrab

import edges
import psp
from frames import Frames
from library import APP

NEUTRAL = bytes(16)
# "Sharp" video profile, by core: it draws finer than the console did, and RetroArch reduces that
# picture to the same place and size as in Native, which also smooths the edges. Without it PPSSPP
# draws at 480x272 and the picture is enlarged more than twice. Twice the PS2's and PS1's own size
# already covers a 600-line panel. Films inside a game keep the size they were recorded in.
# The other emulators draw the console's own few pixels: that picture goes through the filter of edges.py. The rest gets the
# plain smoothing: without a graphics chip the filter takes 26 ms of a processor for each picture, and RetroArch has another
# kind of filter for Vulkan and for the emulators that ask for a recent OpenGL, whose pictures need it less (640x480).
FINE = {
    "ppsspp": {"ppsspp_internal_resolution": "1920x1088"},
    "pcsx2": {"pcsx2_upscale_multiplier": "2x"},
    "play": {"play_res_multi": "2x"},
    "pcsx_rearmed": {"pcsx_rearmed_neon_enhancement_enable": "enabled"},
}
# "Full screen" picture format, for consoles made for a 4:3 television: the picture fills the panel.
# PCSX2 also applies the game's own widescreen patch when it knows one: nothing is stretched then.
WIDE = {"pcsx2": {"pcsx2_widescreen_hint": "enabled (16:9)"}}
# RetroArch goes by the console's screen here, not by the sound (audio_sync). Flycast must then be told to emulate one turn of
# that screen at a time: left alone it waits for the game's next picture, and a game that draws 30 a second plays twice too fast.
PACE = {"flycast": {"reicast_vblank_pacing": "enabled"}}
TELEVISION = {"nes", "snes", "megadrive", "megacd", "mastersystem", "sg1000", "n64", "psx", "ps2", "gamecube", "wii",
              "dreamcast", "saturn", "neogeo", "fbneo", "xbox", "atari2600", "atari7800", "atarist", "amiga"}


RECENT_GL = {"n64", "dreamcast", "gamecube", "wii", "wiiu", "3ds"}


def driver_for(platform):
    # RPCS3 (PS3) and Xenia (Xbox 360) only render through Vulkan.
    if platform in ("xbox360", "ps3"):
        return "vulkan"
    if platform == "psvita":
        return "glcore" if os.getenv("PG_VITA_VIDEO") == "glcore" else "vulkan"
    return "glcore" if platform == "xbox" else "gl"


def video_env(driver, mode):
    if driver != "vulkan":
        return {}
    # Xvfb has no DRI3. Present via the Mesa X11 copy path. The Vulkan
    # device still does the rendering, without VirtualGL.
    env = {"MESA_VK_WSI_DEBUG": "sw,noshm"}
    if mode == "intel":
        # Never silently fall back to llvmpipe when Intel was requested.
        env["VK_DRIVER_FILES"] = "/usr/share/vulkan/icd.d/intel_icd.json"
    return env


def launcher(mode, driver="gl"):
    if driver == "vulkan":
        return ["retroarch"]
    if mode == "cpu":
        return ["retroarch"]
    if mode not in ("intel", "egl-test"):
        raise ValueError("Mode de rendu inconnu")
    # egl0 is the first *usable* EGL device. The host checks both the DRM fd
    # and RetroArch's GL renderer before handing over the real screen.
    return ["/opt/VirtualGL/bin/vglrun", "+v", "-d", "egl0", "-c", "proxy", "retroarch"]


def using_render_node(pid, node="/dev/dri/renderD128"):
    import stat
    target = os.stat(node)
    if not stat.S_ISCHR(target.st_mode):
        return False
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            item = fd.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(item.st_mode) and item.st_rdev == target.st_rdev:
            return True
    return False


def controls(mask, axes, platform):
    # Also provide digital directions for cores expecting a D-pad only.
    if platform not in ("psp","psx"):
        for i, val in enumerate(axes[:2]):
            if abs(val) >= 14500:
                mask |= 1 << ((18 if i == 0 else 16) + int(val > 0))
    for i, trigger in enumerate(axes[4:]):
        if trigger >= 16000:
            mask |= 1 << (6+i)
    return struct.pack("<I4h2H", mask, *axes)


def config(data, game, core=None, folder=None, wide=False, sound=None, smooth=False, filtered=False, fast=None):
    saves = data / "saves" / game.platform
    saves.mkdir(parents=True, exist_ok=True)
    # PSP assets live in the image. Save files and optional BIOS files live on the host.
    system = data / "system"
    system.mkdir(exist_ok=True)
    assets = system / "PPSSPP"
    if not assets.exists():
        assets.symlink_to(APP / "system/PPSSPP", target_is_directory=True)
    driver = driver_for(game.platform)
    options = dict(video_driver=driver, video_context_driver="vk_x" if driver=="vulkan" else "x", video_fullscreen="true",
                   video_windowed_fullscreen="true", video_vsync="false", vrr_runloop_enable="true", fastforward_ratio="1.0",
                   midi_driver="null", video_smooth="true" if smooth else "false",
                   video_force_aspect="true", video_threaded="false", audio_enable="true", audio_driver="sdl2", audio_sync="false",
                   input_driver="x", input_autodetect_enable="false", input_joypad_driver="null",
                   input_enable_hotkey="rctrl", input_exit_emulator="escape",
                   quit_press_twice="false", config_save_on_exit="false", gamemode_enable="false",
                   menu_driver="ozone", user_language="2", cache_directory="/tmp",
                   system_directory=system, savefile_directory=saves, savestate_directory=saves,
                   autosave_interval="10", core_info_cache_enable="false",
                   libretro_info_path="/usr/share/libretro/info", assets_directory="/usr/share/libretro/assets")
    if game.platform == "psp":
        # PPSSPP 2 offers VR views RetroArch does not know, twice per frame: 120 log lines a second.
        options.update(frontend_log_level="2")
    if wide:
        # 24 is ASPECT_RATIO_FULL. video_force_aspect alone keeps the core's ratio.
        options.update(aspect_ratio_index="24", video_force_aspect="false", video_smooth="true")
    if core or fast:
        chosen = folder / "core-options.cfg"
        chosen.write_text(lines({**(core or {}), **(fast or {})}))
        options.update(global_core_options="true", core_options_path=chosen)
    if core:
        options.update(video_smooth="true")
    if filtered:
        # The preset itself comes with --set-shader. The key takes the filter away and puts it back (show_filter), without the
        # message RetroArch would write over the game for two seconds.
        options.update(video_shader_enable="true", input_shader_toggle="f12", video_font_enable="false")
    options.update(sound or {})
    return lines(options)


def lines(options):
    return "".join(f'{key} = "{value}"\n' for key, value in options.items())


def field(value):
    return struct.pack(">H", len(value)) + value


class Retro:
    sharp = False   # the "Sharp" video profile (FINE)
    wide = False    # the "Full screen" picture format (WIDE)
    filtered = smooth = False   # this game's picture goes through the filter of edges.py; it does now (show_filter)
    pressed = 0
    frames = None   # says when the game draws (frames.py)
    sound = None    # RetroArch's options for a sound someone hears (salon/sound.py)

    def __init__(self, data, size):
        self.data = data
        self.size = size
        self.process = self.display = self.conn = None
        self.pad = tempfile.TemporaryFile()
        self.keys(NEUTRAL)
        self.paused = False
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.x = C.CDLL("libX11.so.6")
        self.test = C.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.argtypes = [C.c_char_p]
        self.x.XOpenDisplay.restype = C.c_void_p
        self.x.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]
        self.x.XKeysymToKeycode.restype = C.c_ubyte
        self.x.XFlush.argtypes = self.x.XCloseDisplay.argtypes = [C.c_void_p]
        self.test.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]

    def screen(self):
        # No TCP X server or public VNC. Authorize clients with a per-session X cookie.
        auth = self.folder / "auth"
        cookie = secrets.token_bytes(16)
        auth.write_bytes(b"\xff\xff" + field(b"") + field(b"") +
                         field(b"MIT-MAGIC-COOKIE-1") + field(cookie))
        os.environ["XAUTHORITY"] = str(auth)
        w, h = self.size
        self.display = subprocess.Popen(
            ["Xvfb", "-displayfd", "1", "-nolisten", "tcp", "-noreset",
             "-screen", "0", f"{w}x{h}x24", "-auth", str(auth)], stdout=subprocess.PIPE)
        if not select.select([self.display.stdout], [], [], 6)[0]:
            raise TimeoutError("Démarrage Xvfb")
        number = self.display.stdout.readline().strip()
        if not number.isdigit():
            raise OSError("Affichage Xvfb indisponible")
        self.name = ":" + number.decode()
        self.conn = self.x.XOpenDisplay(self.name.encode())
        if not self.conn:
            raise OSError("Accès à l'écran virtuel")
        try:
            self.frames = Frames(int(number), cookie)
        except OSError as err:      # pictures are then taken on our own clock
            print("Images du jeu •", err, flush=True)

    def start(self, game):
        if not self.conn:
            self.screen()
        cfg = self.folder / "retroarch.cfg"
        name = game.core.name.removesuffix("_libretro.so")
        wide = self.wide and game.platform in TELEVISION
        core = {**(FINE.get(name, {}) if self.sharp else {}), **(WIDE.get(name, {}) if wide else {})}
        mode = os.getenv("PG_RENDER","cpu")
        driver = driver_for(game.platform)
        softer = self.sharp and name not in FINE
        able = mode != "cpu" or os.getenv("PG_EDGES") == "1"        # the latter for tests
        self.filtered = self.smooth = softer and able and driver == "gl" and game.platform not in RECENT_GL
        self.pressed = 0
        fast = psp.options(self.data / "saves" / game.platform) if name == "ppsspp" else {}
        pace = {**PACE.get(name, {}), **fast}
        cfg.write_text(config(self.data, game, core, self.folder, wide, self.sound, softer and not self.filtered, self.filtered, pace))
        if core or wide or softer or fast:
            print("Image •", game.platform, name, "plein écran" if wide else "format d'origine", *core.values(),
                  *["contours lissés" if self.filtered else "adoucie"]*softer, *["PSP rapide"]*bool(fast), flush=True)
        if game.platform in ("xbox", "xbox360", "psvita", "ps3"):
            print("PG vidéo",game.platform,driver,mode,flush=True)
        print("Démarrage", game.core.name, repr(game.path.name), self.size, flush=True)
        self.process = subprocess.Popen(
            launcher(mode,driver) + ["--verbose", "--config", str(cfg)] +
            (["--set-shader", str(edges.install(self.folder))] if self.filtered else []) + ["-L", str(game.core), str(game.path)],
            env=dict(os.environ, **video_env(driver,mode), DISPLAY=self.name, SDL_AUDIODRIVER="dummy", PG_PAD_FD=str(self.pad.fileno())),
            pass_fds=(self.pad.fileno(),), cwd=self.data)
        self.paused = False
        self.started = time.monotonic()

    def frame(self):
        return ImageGrab.grab(xdisplay=self.name)

    def keys(self, state):
        os.pwrite(self.pad.fileno(),state,0)

    def hotkey(self, sym, down):
        # Only RetroArch's hotkeys go through the private X server: right Ctrl and a key.
        for code in (0xffe4,sym) if down else (sym,0xffe4):
            code = self.x.XKeysymToKeycode(self.conn, code)
            self.test.XTestFakeKeyEvent(self.conn, code, down, 0)
        self.x.XFlush(self.conn)

    def quit_key(self, down):
        self.hotkey(0xff1b, down)

    def show_filter(self, wanted, now):
        """With the filter of edges.py, or the console's own pixels: to compare them during a game."""
        if self.pressed:
            if now-self.pressed > .1:
                self.pressed = 0
                self.hotkey(0xffc9, False)      # F12
        elif self.filtered and wanted != self.smooth:
            self.pressed = now
            self.smooth = wanted
            self.hotkey(0xffc9, True)

    def pause(self, value):
        self.keys(NEUTRAL)
        if self.process and self.process.poll() is None and self.paused != value:
            self.process.send_signal(signal.SIGSTOP if value else signal.SIGCONT)
            self.paused = value

    def stop(self):
        self.pause(False)
        proc = self.process
        if proc and proc.poll() is None:
            # Let RetroArch flush saves before considering a signal.
            self.quit_key(True)
            time.sleep(.15)
            self.quit_key(False)
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                terminate(proc)
        self.process = None

    def close(self):
        try:
            self.stop()
        finally:
            if self.conn:
                self.x.XCloseDisplay(self.conn)
                self.conn = None
            if self.frames:
                self.frames.close()
                self.frames = None
            if self.display:
                terminate(self.display)
                self.display.stdout.close()
            self.pad.close()
            self.temp.cleanup()


def terminate(proc):
    proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
