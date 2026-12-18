"""Headless exercise of Play! and the bundled pad adapter. No external game, BIOS or save."""
import os
from pathlib import Path
import tempfile
import time

from PIL import ImageChops
from library import Game
from ps2card import ps2
from sound import SoundRetro


def check(root, mode, size):
    width, height = size
    margin = (width - 4 * height // 3) // 2
    expected = (margin, 0, width - margin, height)
    path = root / 'card.elf'
    path.write_bytes(ps2(mode))
    retro = SoundRetro(root, size)
    try:
        retro.start(Game('@test', path, 'ps2', 'Portall', 'play'))
        start = time.monotonic()
        consecutive = 0
        box = None
        while time.monotonic() - start < 13:
            time.sleep(.16)
            if retro.process.poll() is not None:
                raise RuntimeError(f'Play! exited with {retro.process.returncode}')
            im = retro.frame().convert('RGB')
            # Only count the green PS2 sprite. Ignore overlays and the black border.
            r, g, b = im.split()
            green = ImageChops.subtract(g, ImageChops.lighter(r,b))
            box = green.point(lambda v: 255 if v > 150 else 0).getbbox()
            consecutive = consecutive + 1 if box == expected else 0
            if consecutive >= 4:
                print(f'PG-PS2 OK {mode} {width}x{height} -> {width-2*margin}x{height} {box}', flush=True)
                return
        raise RuntimeError(f'PG-PS2 {mode} zone={box} attendu={expected}')
    finally:
        retro.close()


def main():
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        os.environ.update(HOME=work, XDG_RUNTIME_DIR=work, MESA_SHADER_CACHE_DISABLE='true')
        check(root, 'ntsc', (1024, 600))
        check(root, 'ntsc-pal', (1024, 600))
        print('PG-PS2 PAL1 OK', flush=True)


if __name__ == '__main__':
    main()
