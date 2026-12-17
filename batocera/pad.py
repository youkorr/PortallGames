"""Batocera x86_64. Read controller states on SSH stdin only."""
import os, sys, struct, time, signal, shutil, glob, subprocess, select
from fcntl import ioctl
from pathlib import Path

# PAPP buttons A B X Y LB RB Select Start L3 R3 Misc -> Linux Xbox layout.
buttons={0:304,1:305,2:307,3:308,4:310,5:311,8:314,9:315,10:317,11:318,13:316}
axes={0:(-32768,32767),1:(-32768,32767),2:(0,255),3:(-32768,32767),
      4:(-32768,32767),5:(0,255),16:(-1,1),17:(-1,1)}

def setup(fd):
    for typ,cmd,codes in [(1,0x40045565,buttons.values()),(3,0x40045567,axes)]:
        ioctl(fd,0x40045564,typ)
        for code in codes: ioctl(fd,cmd,code)
    limits=[0]*256
    for code,(lo,hi) in axes.items():
        limits[code]=hi
        limits[64+code]=lo
        if lo==-32768: limits[192+code]=4096
    os.write(fd,struct.pack('<80sHHHHI256i',b'Microsoft X-Box 360 pad',3,0x045e,0x028e,0x114,0,*limits))
    ioctl(fd,0x5501)

def events(mask,data):
    lx,ly,rx,ry,lt,rt=struct.unpack('<4h2H',data)
    def bit(i): return (mask>>i)&1
    for i,code in buttons.items(): yield 1,code,bit(i)
    for code,value in zip(axes,(lx,ly,lt//257 or 255*bit(6),rx,ry,rt//257 or 255*bit(7),
                                bit(19)-bit(18),bit(17)-bit(16))):
        yield 3,code,value
    yield 0,0,0

def emit(fd,mask,data):
    os.write(fd,b''.join(struct.pack('<qqHHi',0,0,*e) for e in events(mask,data)))

def retro():
    return [int(p.split('/')[2]) for p in glob.glob('/proc/[0-9]*/comm')
            if match(p)]

def match(p):
    try: return Path(p).read_text().strip()=='retroarch'
    except OSError: return False

def run(fd):
    buffer=b''
    last=report=0
    hold=None
    running=[]
    old=-1
    while True:
        ready=select.select([0],[],[],0.25)[0]
        now=time.monotonic()
        if now-report>1:
            active=retro()
            if active!=running:
                print('RetroArch',active or 'arrêté')
                running=active
            report=now
        if last and now-last>1.5:
            emit(fd,0,bytes(12))
            last=0
            hold=None
        if not ready: continue
        chunk=os.read(0,4096)
        if not chunk: return
        buffer+=chunk
        while b'\n' in buffer:
            line,buffer=buffer.split(b'\n',1)
            if not line.startswith(b'PAD '):
                print(line.decode(errors='replace'))
                continue
            _,num,raw=line.split()
            mask=int(num)
            data=bytes.fromhex(raw.decode())
            last=now
            if mask!=old:
                print('Pad %08x'%mask,struct.unpack('<4h2H',data))
                old=mask
            emit(fd,mask,data)
            if mask&(1<<30):
                if hold is None: hold=now
                elif now-hold>=2:
                    for pid in retro():
                        print('EXIT RetroArch',pid)
                        os.kill(pid,signal.SIGINT)
                    hold=float('inf')
            else: hold=None

if __name__=='__main__':
    if not shutil.which('retroarch'): sys.exit('RetroArch introuvable')
    print('RetroArch',shutil.which('retroarch'),glob.glob('/usr/lib/libretro/*nes*so'))
    if not Path('/dev/uinput').exists(): subprocess.run(['modprobe','uinput'],check=True)
    with open('/dev/uinput','wb',buffering=0) as dev:
        setup(dev.fileno())
        try:
            print('Manette virtuelle créée')
            dest=Path('/userdata/roms/nes/Portall-Comete.nes')
            if not dest.exists():
                with dest.open('xb') as f: f.write(rom)
                print('Comète ajoutée. Actualiser la liste des jeux.')
            else: print('Fichier existant conservé',dest)
            run(dev.fileno())
        finally: ioctl(dev.fileno(),0x5502)
