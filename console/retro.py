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

from PIL import Image, ImageGrab

from library import APP

NEUTRAL = bytes(16)
# "Sharp" video profile: the core draws much finer than the console did, and RetroArch halves
# that picture to fill a screen of this size, which also smooths the edges; frame() centres it.
# Without it PPSSPP draws at 480x272 and the picture is enlarged more than twice.
# (No custom viewport: RetroArch 1.18 and 1.20 do not place it alike.)
FINE = {"psp": ((960, 544), {"ppsspp_internal_resolution": "1920x1088"})}


def fine_picture(platform, size):
    """The picture's size on a screen of this size and the core's options, or None."""
    if platform not in FINE:
        return None
    (w, h), options = FINE[platform]
    sw, sh = size
    if sw < w or sh < h:
        return None
    if min(sw / w, sh / h) >= 1.25:
        # A larger screen: fill it, a little less reduced.
        k = min(sw / w, sh / h)
        w, h = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    return (w, h), options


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


def config(data, game, core=None, folder=None):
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
                   midi_driver="null", video_smooth="false",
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
    if core:
        chosen = folder / "core-options.cfg"
        chosen.write_text(lines(core))
        options.update(video_smooth="true", global_core_options="true", core_options_path=chosen)
    return lines(options)


def lines(options):
    return "".join(f'{key} = "{value}"\n' for key, value in options.items())


def field(value):
    return struct.pack(">H", len(value)) + value


class Retro:
    sharp = False   # the "Sharp" video profile (FINE)

    def __init__(self, data, size):
        self.data = data
        self.size = self.drawn = size     # the picture sent, and the private display's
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
        auth.write_bytes(b"\xff\xff" + field(b"") + field(b"") +
                         field(b"MIT-MAGIC-COOKIE-1") + field(secrets.token_bytes(16)))
        os.environ["XAUTHORITY"] = str(auth)
        w, h = self.drawn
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

    def start(self, game):
        fine = fine_picture(game.platform, self.size) if self.sharp else None
        drawn = fine[0] if fine else self.size
        if self.conn and drawn != self.drawn:
            self.close_screen()
        self.drawn = drawn
        if not self.conn:
            self.screen()
        cfg = self.folder / "retroarch.cfg"
        cfg.write_text(config(self.data, game, fine and fine[1], self.folder))
        if fine:
            print("Netteté •", game.platform, "dessin", *fine[1].values(), "• image %d × %d" % drawn, flush=True)
        mode = os.getenv("PG_RENDER","cpu")
        driver = driver_for(game.platform)
        if game.platform in ("xbox", "xbox360", "psvita", "ps3"):
            print("PG vidéo",game.platform,driver,mode,flush=True)
        print("Démarrage", game.core.name, repr(game.path.name), self.size, flush=True)
        self.process = subprocess.Popen(
            launcher(mode,driver) + ["--verbose", "--config", str(cfg), "-L", str(game.core), str(game.path)],
            env=dict(os.environ, **video_env(driver,mode), DISPLAY=self.name, SDL_AUDIODRIVER="dummy", PG_PAD_FD=str(self.pad.fileno())),
            pass_fds=(self.pad.fileno(),), cwd=self.data)
        self.paused = False
        self.started = time.monotonic()

    def frame(self):
        im = ImageGrab.grab(xdisplay=self.name)
        if self.drawn == self.size:
            return im
        full = Image.new("RGB", self.size)
        full.paste(im, ((self.size[0] - im.width) // 2, (self.size[1] - im.height) // 2))
        return full

    def keys(self, state):
        os.pwrite(self.pad.fileno(),state,0)

    def quit_key(self, down):
        # Only the RetroArch exit hotkey goes through the private X server.
        for sym in (0xffe4,0xff1b) if down else (0xff1b,0xffe4):
            code = self.x.XKeysymToKeycode(self.conn, sym)
            self.test.XTestFakeKeyEvent(self.conn, code, down, 0)
        self.x.XFlush(self.conn)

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

    def close_screen(self):
        if self.conn:
            self.x.XCloseDisplay(self.conn)
            self.conn = None
        if self.display:
            terminate(self.display)
            self.display.stdout.close()
            self.display = None

    def close(self):
        try:
            self.stop()
        finally:
            self.close_screen()
            self.pad.close()
            self.temp.cleanup()


def terminate(proc):
    proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
