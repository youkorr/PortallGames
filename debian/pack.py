import base64,gzip,pathlib,tarfile,io
here=pathlib.Path(__file__).resolve().parent
src=here.parent
pad=(src/'batocera/pad.py').read_text().split("if __name__")[0]
pad+="""
if not Path('/dev/uinput').exists(): subprocess.run(['modprobe','uinput'],check=True)
with open('/dev/uinput','wb',buffering=0) as dev:
    fd=dev.fileno()
    setup(fd)
    while True:
        try:
            with open('/dev/virtio-ports/org.portall.pad','rb',buffering=0) as chan:
                os.dup2(chan.fileno(),0)
                run(fd)
        except (ValueError,OSError,struct.error):
            pass
        finally:
            emit(fd,0,bytes(12))
        time.sleep(.25)
"""
pad=pad.replace('buffer+=chunk','buffer+=chunk\n        if len(buffer)>16384: raise ValueError()')
compile(pad,'guest-pad','exec')
def embed(data,path):
    return "echo "+base64.b64encode(gzip.compress(data,mtime=0)).decode()+" | base64 -d | gzip -dc >"+path
guest=(here/'guest.sh').read_text().replace('# EMBED',embed(pad.encode(),'/usr/local/bin/pg-pad.py')+'\n'+embed((src/'nes/Comete.nes').read_bytes(),'/home/player/roms/Comete.nes'))
with tarfile.open(src/'downloads/Debian-Tower-test1.tgz','w:gz') as f:
    for name in ['install.sh','vm.xml','README.md','../batocera/bridge.py']:
        f.add(here/name,arcname=pathlib.Path(name).name)
    t=tarfile.TarInfo('user-data')
    t.size=len(guest.encode())
    f.addfile(t,io.BytesIO(guest.encode()))
