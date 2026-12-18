"""Derive the two unchanged base modules from the exact published catalogue sources."""
from pathlib import Path
import sys

repo=Path(__file__).resolve().parents[2]
target=Path(sys.argv[1])
code=(repo/'downloads/Portall-Unraid.sh').read_text()
lib=code.split("cat > library.py <<'END_PG'\n",1)[1].split('\nEND_PG\n',1)[0]
(target/'library.py').write_text(lib+'\n')
retro=(repo/'console/retro.py').read_text()
assert retro.count('SDL_AUDIODRIVER="dummy",')==1
retro=retro.replace('SDL_AUDIODRIVER="dummy",','**self.sound_env,')
retro=retro.replace('audio_driver="sdl2",','audio_driver="sdl2", audio_out_rate="48000", microphone_enable="false",')
(target/'retro.py').write_text(retro)
