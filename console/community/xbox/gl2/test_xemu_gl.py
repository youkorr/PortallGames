"""Verify the Xbox options. Run as a script to probe the actual core."""
from contextlib import redirect_stdout
from pathlib import Path
import io
import os
import resource
import tempfile
import unittest
from unittest.mock import patch

from library import Game
from retro import config, launch_error
from sound import SoundRetro
from test_discs import disc


class XboxVideo(unittest.TestCase):
    def test_isolated_options(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            session = root / "session"
            session.mkdir()
            options = session / "xemu-options.cfg"
            game = Game("test", root / "a.iso", "xbox", "test")
            cases = (({}, "recompiler", "4:3"),
                     ({"PG_XEMU_CPU": "auto"}, None, "4:3"),
                     ({"PG_XEMU_CPU": "direct"}, "direct", "4:3"),
                     ({"PG_XEMU_CPU": 'bad"\nkey="1'}, "recompiler", "4:3"),
                     ({"PG_XEMU_ASPECT": "16:9"}, "recompiler", "16:9"),
                     ({"PG_XEMU_ASPECT": "letterbox"}, "recompiler", "letterbox"),
                     ({"PG_XEMU_ASPECT": 'bad"\nkey="1'}, "recompiler", "4:3"))
            for env, cpu, aspect in cases:
                clean = {k: v for k, v in os.environ.items() if k not in ("PG_XEMU_CPU", "PG_XEMU_ASPECT")}
                with patch.dict(os.environ, {**clean, **env}, clear=True):
                    settings = config(root, game, session=session)
                self.assertIn('video_driver = "glcore"', settings)
                self.assertIn('global_core_options = "true"', settings)
                self.assertIn('game_specific_options = "false"', settings)
                self.assertIn(f'core_options_path = "{options}"', settings)
                expected = 'xemu_renderer = "opengl"\n'
                if cpu:
                    expected += f'xemu_cpu_core = "{cpu}"\n'
                expected += f'xemu_video_aspect = "{aspect}"\n'
                self.assertEqual(options.read_text(), expected)
                options.write_text('xemu_renderer = "vulkan"\n')
            self.assertFalse((root / "system/xemu").exists())

    def test_no_other_console_changes(self):
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, PG_XEMU_CPU="recompiler"):
            root = Path(work)
            for platform in ("xbox360", "psvita", "ps2", "saturn", "psp"):
                game = Game("test", root / "a.iso", platform, "test")
                self.assertEqual(config(root, game, session=root), config(root, game))
            self.assertFalse((root / "xemu-options.cfg").exists())
            self.assertEqual(launch_error("xbox", "[xemu] Vulkan: no queue family for graphics, compute and present"), "vulkanfail")
            self.assertIsNone(launch_error("xbox", "[xemu] Using OpenGL HW rendering"))


def negotiate():
    """Verify the API choice before machine startup using no personal files."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        override = root / "player/.config/retroarch/config/xemu"
        override.mkdir(parents=True)
        (override / "xemu.opt").write_text('xemu_renderer = "vulkan"\n')
        game = Game("test", root / "test.iso", "xbox", "Test")
        game.path.write_bytes(disc([(b"default.xbe", b"XBEH")]))
        folder = root / "system/xemu"
        folder.mkdir(parents=True)
        # These deliberately empty files cannot boot. xemu will exit after
        # negotiating graphics and reaching machine initialization.
        for name in ("mcpx_1.0.bin", "Complex_4627v1.03.bin", "xbox_hdd.qcow2"):
            (folder / name).touch()
        env = dict(HOME=str(root / "player"), XDG_RUNTIME_DIR=work, PG_RENDER="cpu",
                   MESA_SHADER_CACHE_DISABLE="true", LP_NUM_THREADS="2")
        with patch.dict(os.environ, **env), redirect_stdout(io.StringIO()) as log:
            player = SoundRetro(root, (1024, 600))
            try:
                player.start(game)
                player.process.wait(timeout=10)
            finally:
                player.close()
        result = log.getvalue()
        for line in result.splitlines():
            if "[xemu]" in line and any(word in line for word in
                    ("built from commit", "Requesting ", "HW rendering", "trying fallback", "CPU Core:")):
                print(line)
        if ("[xemu] Requesting OpenGL" not in result or
                "[xemu] Using OpenGL HW rendering" not in result or
                "[xemu] Using Vulkan HW rendering" in result):
            raise SystemExit("xemu • Sélection OpenGL non confirmée")
        print("xemu • OpenGL sélectionné. Ce contrôle s’arrête avant le démarrage du jeu.")


if __name__ == "__main__":
    negotiate()
