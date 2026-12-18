"""Reuse the frozen catalogue 1 library and base launcher with catalogue 3 settings."""
from pathlib import Path
import sys

repo=Path(__file__).resolve().parents[2]
target=Path(sys.argv[1])
code=(repo/'downloads/Portall-Unraid.sh').read_text()
lib=code.split("cat > library.py <<'END_PG'\n",1)[1].split('\nEND_PG\n',1)[0]
lib=lib.replace('gcm iso rvz gcz','gcm iso rvz gcz ciso wia dol elf')
lib=lib.replace('wbfs iso rvz gcz','wbfs iso rvz gcz ciso wia dol elf wad')
lib=lib.replace('iso chd cso cue zso','iso chd cso cue zso ciso gz elf m3u isz')
lib=lib.replace('iso cso pbp','iso cso pbp chd')
lib=lib.replace('    title: str','    title: str\n    engine: str = ""')
lib=lib.replace('name = SYSTEMS[self.platform][1] +','name = (self.engine or SYSTEMS[self.platform][1]) +')
(target/'library.py').write_text(lib+'\n')
retro=(repo/'console/retro.py').read_text()
assert retro.count('SDL_AUDIODRIVER="dummy",')==1
retro=retro.replace('SDL_AUDIODRIVER="dummy",','**self.sound_env,')
retro=retro.replace('audio_driver="sdl2",','audio_driver="sdl2", audio_out_rate="48000", microphone_enable="false",')
retro=retro.replace('if not assets.exists():','if not assets.exists() and not assets.is_symlink():')
retro=retro.replace('("psp","psx")','("psp","psx","ps2","wii","gamecube","n64","dreamcast","3ds")')
retro=retro.replace('saves = data / "saves" / game.platform','saves = data / "saves" / ("ps2-play" if game.engine=="play" else game.platform)')
(target/'retro.py').write_text(retro)
