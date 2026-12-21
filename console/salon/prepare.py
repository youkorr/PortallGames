"""Stage the shared catalogue and the multi-player, stereo version of the launcher."""
from pathlib import Path
import sys

repo=Path(__file__).resolve().parents[2]
target=Path(sys.argv[1])
(target/'library.py').write_bytes((repo/'console/community/library.py').read_bytes())
retro=(repo/'console/retro.py').read_text()
assert retro.count('SDL_AUDIODRIVER="dummy",')==1
retro=retro.replace('SDL_AUDIODRIVER="dummy",','**self.sound_env,')
retro=retro.replace('audio_driver="sdl2",','audio_driver="sdl2", audio_out_rate="48000", microphone_enable="false",')
retro=retro.replace('if not assets.exists():','if not assets.exists() and not assets.is_symlink():')
retro=retro.replace('("psp","psx")','("psp","psx","ps2","wii","gamecube","n64","dreamcast","3ds","xbox","xbox360","psvita","ps3","wiiu")')
retro=retro.replace('saves = data / "saves" / game.platform','saves = data / "saves" / (game.platform+"-"+game.engine if game.engine else game.platform)')
(target/'retro.py').write_text(retro)
