"""Experimental stereo to the Launcher's existing audio sink. No USB or Bluetooth on Unraid."""
from collections import deque
import os
import select
import struct
import threading
import time
from retro import Retro

# RetroArch's sound goes to a pipe as the game makes it, through ALSA: no device, so no clock on the way. "linear" keeps
# RetroArch to whole numbers. Until 27 December 2026 it went through SDL's file writer, whose clock is a pause of whole
# milliseconds, 21 in place of 21.33: 1 % too fast. RetroArch's SDL driver cannot follow a clock ("Rate control was
# desired, but driver does not support needed features"): it filled the holes with silence, four times a second.
ALSA='pcm.pg { type linear slave { format S16_LE pcm { type file format raw file "%s" slave.pcm { type null } } } }\n'
CONFIG=dict(audio_driver='alsa',audio_device='pg',audio_latency='8',audio_rate_control='false')


class PCM:
    # 20 ms of signed little-endian stereo at 48 kHz. A slow receiver drops old blocks: a quarter of a second of them
    # may wait, longer than a dongle's radio keeps the Wi-Fi silent. With 60 ms, each silence was a hole in the sound.
    frames=960
    block=frames*4
    waiting=12

    def __init__(self):
        self.packets=deque(maxlen=self.waiting)
        self.lost=0
        self.thread=None
        self.stop_event=threading.Event()
        self.sent=0

    def start(self,path):
        self.stop_event.clear()
        if path.exists():
            path.unlink()
        os.mkfifo(path,0o600)
        self.fd=os.open(path,os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC)
        self.thread=threading.Thread(target=self.read,daemon=True)
        self.thread.start()
        self.next=0
        self.sent=0
        alsa=path.with_suffix('.conf')
        alsa.write_text(ALSA%path)
        # The SDL names are for an edition whose retro.py does not know CONFIG yet: it has its sound, the old way.
        return dict(ALSA_CONFIG_PATH=str(alsa),
                    SDL_AUDIODRIVER='disk',SDL_DISKAUDIOFILE=str(path),SDL_DISKAUDIOFILEIN='/dev/zero')

    def read(self):
        buf=bytearray()
        while not self.stop_event.is_set():
            if select.select([self.fd],[],[],.04)[0]:
                buf.extend(os.read(self.fd,16384))
                while len(buf)>=self.block:
                    self.lost+=len(self.packets)==self.waiting
                    self.packets.append(bytes(buf[:self.block]))
                    del buf[:self.block]

    def pop(self):
        now=time.monotonic()
        if not self.packets or now<self.next:
            return None
        raw=self.packets.popleft()
        self.next=max(self.next+.020,now+.010)
        self.sent+=1
        if self.sent==1:
            print('Audio P4 • PCM stéréo 48 kHz',flush=True)
        return struct.pack('<HBBHHHHI',0,16,0,0,0,2,48000,len(raw)<<10)+raw

    def close(self):
        if self.thread:
            self.stop_event.set()
            self.thread.join()
            os.close(self.fd)
            self.thread=None
        self.packets.clear()


class SoundRetro(Retro):
    sound_enabled=False

    def __init__(self,data,size):
        super().__init__(data,size)
        self.audio=PCM()

    def keys(self,state):
        if len(state) not in (16,64):
            raise ValueError('Invalid input length')
        super().keys(state.ljust(64,b'\0'))

    def start(self,game):
        self.sound_env=self.audio.start(self.folder/'sound.pcm') if self.sound_enabled else {'SDL_AUDIODRIVER':'dummy'}
        self.sound=CONFIG if self.sound_enabled else None
        super().start(game)

    def pause(self,value):
        super().pause(value)
        self.audio.packets.clear()

    def stop(self):
        try:
            super().stop()
        finally:
            self.audio.close()
