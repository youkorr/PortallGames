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
import threading
import time

from PIL import ImageGrab

from library import APP

NEUTRAL = bytes(16)
# Settings validated on Tower with Zapper and Xyanide (OpenGL, recompiler, 4:3).
XEMU_CPU = ("recompiler", "direct")
XEMU_ASPECT = ("4:3", "16:9", "letterbox")
WATCHED = ("psvita", "xbox", "xbox360")


def launch_error(platform, line):
    """Translate only evidence from the running core, never infer from a filename."""
    s = line.lower()
    if "no space left on device" in s:
        return "nospace"
    if ("failed to create vulkan renderer" in s or "failed to get vulkan hw render interface" in s
            or "no queue family for graphics, compute and present" in s):
        return "vulkanfail"
    if platform == "psvita":
        if ("pkg needs its license" in s or "encrypted and has no license" in s or
                ("encrypted and its license" in s and "is missing" in s)):
            return "vitacopy"
        if "base game not installed" in s:
            return "vitabase"
        if "not a ps vita pkg" in s or "no valid game content found" in s:
            return "vitapkg"
        if ("game installation/verification failed" in s or "the content is closed again" in s
                or "failed to load game (error" in s or "failed to start game (error" in s):
            return "vitastart"
    if platform == "xbox360" and "launchpath failed 0xc00000bb" in s:
        return "x360format"
    if platform == "xbox":
        if "mcpx boot rom not found" in s:
            return "mcpx"
        if "xbox bios not found" in s or "bios image not found" in s:
            return "xboxbios"
        if ("xbox hdd image not found" in s or
                (".qcow2" in s and any(v in s for v in ("read-only", "cannot open", "could not open",
                                                       "permission denied", "failed to get")))):
            return "xboxdisk"


class LaunchWatch:
    """Drain logs continuously. Only retain one reason, never paths or credentials."""
    def __init__(self, platform):
        self.platform = platform
        self.reason = None

    def consume(self, stream):
        with stream:
            for raw in iter(lambda: stream.readline(8192), b""):
                line = raw.decode("utf-8", "replace")
                reason = launch_error(self.platform, line)
                if reason and self.reason in (None, "vitastart"):
                    self.reason = reason
                if self.platform == "psvita" and any(w in line.lower() for w in
                        ("zrif", ".rif", "work.bin", "license", "licence", "password", "token=")):
                    if reason:
                        print("PG Vita •",reason,flush=True)
                    continue
                print(line, end="", flush=True)

    def start(self, stream):
        self.reader = threading.Thread(target=self.consume, args=(stream,), daemon=True)
        self.reader.start()


def driver_for(platform):
    if platform == "xbox360":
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
    if platform not in ("psp","psx","ps2","wii","gamecube","n64","dreamcast","3ds","xbox","xbox360","psvita"):
        for i, val in enumerate(axes[:2]):
            if abs(val) >= 14500:
                mask |= 1 << ((18 if i == 0 else 16) + int(val > 0))
    for i, trigger in enumerate(axes[4:]):
        if trigger >= 16000:
            mask |= 1 << (6+i)
    return struct.pack("<I4h2H", mask, *axes)


def config(data, game, *, session=None):
    saves = data / "saves" / ("ps2-play" if game.engine=="play" else game.platform)
    hle = getattr(game, "engine", "") == "yabause"
    if hle:
        saves = data / "saves" / "saturn-yabause"
    saves.mkdir(parents=True, exist_ok=True)
    if hle:
        # Never pass another region's BIOS or an unverified file to Yabause.
        if session is None:
            raise ValueError("A private session directory is required for Yabause")
        system = session / "yabause-system"
        system.mkdir(mode=0o700, exist_ok=True)
    else:
        # PSP assets live in the image. Save files and optional BIOS files live on the host.
        system = data / "system"
        system.mkdir(exist_ok=True)
        assets = system / "PPSSPP"
        if not assets.exists() and not assets.is_symlink():
            assets.symlink_to(APP / "system/PPSSPP", target_is_directory=True)
    driver = driver_for(game.platform)
    options = dict(video_driver=driver, video_context_driver="vk_x" if driver=="vulkan" else "x", video_fullscreen="true",
                   video_windowed_fullscreen="true", video_vsync="false", vrr_runloop_enable="true", fastforward_ratio="1.0",
                   midi_driver="null", video_smooth="false",
                   video_force_aspect="true", video_threaded="false", audio_enable="true", audio_driver="sdl2", audio_out_rate="48000", microphone_enable="false", audio_sync="false",
                   input_driver="x", input_autodetect_enable="false", input_joypad_driver="null",
                   input_enable_hotkey="rctrl", input_exit_emulator="escape",
                   quit_press_twice="false", config_save_on_exit="false", gamemode_enable="false",
                   menu_driver="ozone", user_language="2", cache_directory="/tmp",
                   system_directory=system, savefile_directory=saves, savestate_directory=saves,
                   autosave_interval="10", core_info_cache_enable="false",
                   libretro_info_path="/usr/share/libretro/info", assets_directory="/usr/share/libretro/assets")
    if game.platform in WATCHED:
        # A core that fails during asynchronous loading may request SHUTDOWN.
        # Return control to the library instead of showing the dummy core.
        options["load_dummy_on_core_shutdown"] = "false"
    if game.platform == "xbox" and session is not None:
        # xemu chooses its own API independently of RetroArch's glcore driver.
        # One RetroArch process per title. Keep this file private to the Xbox
        # launch and avoid stale per-core, directory or game overrides.
        xemu_options = session / "xemu-options.cfg"
        xemu_cfg = 'xemu_renderer = "opengl"\n'
        # "auto" leaves the core's default (Direct x86). Unknown values keep
        # the validated settings.
        cpu = os.getenv("PG_XEMU_CPU", XEMU_CPU[0])
        if cpu != "auto":
            xemu_cfg += f'xemu_cpu_core = "{cpu if cpu in XEMU_CPU else XEMU_CPU[0]}"\n'
        aspect = os.getenv("PG_XEMU_ASPECT", XEMU_ASPECT[0])
        xemu_cfg += f'xemu_video_aspect = "{aspect if aspect in XEMU_ASPECT else XEMU_ASPECT[0]}"\n'
        xemu_options.write_text(xemu_cfg, encoding="utf-8")
        options.update(global_core_options="true", game_specific_options="false",
                       core_options_path=xemu_options)
    return "".join(f'{key} = "{value}"\n' for key, value in options.items())


def field(value):
    return struct.pack(">H", len(value)) + value


class Retro:
    def __init__(self, data, size):
        self.data = data
        self.size = size
        self.process = self.display = self.conn = None
        self.watch = None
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

    def start(self, game):
        if not self.conn:
            self.screen()
        cfg = self.folder / "retroarch.cfg"
        cfg.write_text(config(self.data, game, session=self.folder))
        mode = os.getenv("PG_RENDER","cpu")
        driver = driver_for(game.platform)
        if game.platform in ("xbox", "xbox360", "psvita"):
            print("PG vidéo",game.platform,driver,mode,flush=True)
        if game.platform == "xbox":
            print("PG xemu • options de session •",
                  (self.folder / "xemu-options.cfg").read_text().strip().replace("\n", " • "), flush=True)
        print("Démarrage", game.core.name, repr(game.path.name), self.size, flush=True)
        watch = LaunchWatch(game.platform) if game.platform in WATCHED else None
        self.process = subprocess.Popen(
            launcher(mode,driver) + ["--verbose", "--config", str(cfg), "-L", str(game.core), str(game.path)],
            stdout=subprocess.PIPE if watch else None, stderr=subprocess.STDOUT if watch else None,
            env=dict(os.environ, **video_env(driver,mode), DISPLAY=self.name, **self.sound_env, PG_PAD_FD=str(self.pad.fileno())),
            pass_fds=(self.pad.fileno(),), cwd=self.data)
        self.watch = watch
        if watch:
            watch.start(self.process.stdout)
        self.paused = False
        self.started = time.monotonic()

    def frame(self):
        return ImageGrab.grab(xdisplay=self.name)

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
        if self.watch:
            self.watch.reader.join(timeout=.5)
        self.process = None

    def close(self):
        try:
            self.stop()
        finally:
            if self.conn:
                self.x.XCloseDisplay(self.conn)
                self.conn = None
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
