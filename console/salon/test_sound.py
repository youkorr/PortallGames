"""The game's sound, from RetroArch to the packets of the screen: nothing added and nothing missing."""
from array import array
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import sound
from library import Game
from retro import Retro, config

# A NES cartridge of our own that plays one steady 440 Hz note: the least hole in the sound shows.
NOTE=bytes.fromhex('78d8a2ff9aa9018d1540a9bf8d0040a9088d0140a9fd8d0240a9008d0340')


def cartridge():
    here=0xc000+len(NOTE)                       # it stays there, and nothing interrupts it
    code=NOTE+b'\x4c'+here.to_bytes(2,'little')
    ends=b''.join(at.to_bytes(2,'little') for at in (here,0xc000,here))
    return b'NES\x1a\x01\x01'+bytes(10)+code.ljust(16378,b'\xea')+ends+bytes(8192)


class Sound(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)

    def test_blocks_wait_out_a_silent_wifi(self):
        pcm=sound.PCM()
        env=pcm.start(self.data/'sound.pcm')
        self.addCleanup(pcm.close)
        self.assertIn(f'file "{self.data}/sound.pcm"',Path(env['ALSA_CONFIG_PATH']).read_text())
        fd=os.open(self.data/'sound.pcm',os.O_WRONLY)
        self.addCleanup(os.close,fd)
        def play(blocks):
            for n in blocks:
                os.write(fd,bytes([n])*pcm.block)
            until=time.monotonic()+2
            while (not pcm.packets or pcm.packets[-1][0]!=blocks[-1]) and time.monotonic()<until:
                time.sleep(.005)
            return [b[0] for b in pcm.packets]
        self.assertEqual((play(range(1,13)),pcm.lost),(list(range(1,13)),0))      # 240 ms
        self.assertEqual((play(range(13,16)),pcm.lost),(list(range(4,16)),3))     # the oldest go, and are counted
        with redirect_stdout(io.StringIO()):
            self.assertEqual(pcm.pop()[16:],bytes([4])*pcm.block)

    def test_only_a_sound_someone_hears_leaves_sdl(self):
        for heard in (False,True):
            game=sound.SoundRetro(self.data,(64,48))
            game.sound_enabled=heard
            with patch.object(Retro,'start'):
                game.start(None)
            text=config(self.data,Game('x',self.data/'x.nes','nes','x'),sound=game.sound)
            self.assertEqual('audio_driver = "alsa"' in text,heard)
            self.assertEqual('audio_driver = "sdl2"' in text,not heard)
            self.assertEqual('ALSA_CONFIG_PATH' in game.sound_env,heard)
            game.audio.close()

    def test_a_steady_note_has_no_hole(self):
        """The real RetroArch, five seconds."""
        rom=self.data/'note.nes'
        rom.write_bytes(cartridge())
        game=sound.SoundRetro(self.data,(640,480))
        game.sound_enabled=True
        heard=array('h')
        with redirect_stdout(io.StringIO()):
            game.start(Game('@note',rom,'nes','Note'))
            try:
                until=time.monotonic()+20
                while time.monotonic()<until and len(heard)<5*48000*2:
                    packet=game.audio.pop()
                    if packet and (heard or any(packet[16:])):
                        heard.frombytes(packet[16:])
                    time.sleep(.004)
                lost=game.audio.lost
            finally:
                game.close()
        self.assertGreaterEqual(len(heard),5*48000*2,'RetroArch gave too little sound')
        holes=run=0
        for left in heard[9600::2]:                 # the note settles during the first tenth of a second
            run=0 if left else run+1
            holes+=run==48
        self.assertEqual((holes,lost),(0,0))
        self.assertGreater(max(heard),1000)


if __name__=='__main__':
    unittest.main()
