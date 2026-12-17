"""Install Linux x86_64 cores as player, one archive at a time."""
from pathlib import Path
import hashlib, io, re, shutil, tempfile, urllib.request, zipfile

BASE='https://buildbot.libretro.com/nightly/linux/x86_64/latest/'
ASSETS='https://buildbot.libretro.com/assets/system/PPSSPP.zip'
DIGEST='d267e072df8a8cb771d26648f52dda1c01e29376ab335934c0d4c56c2894fe04'
ROOT=Path.home()/'.config/retroarch'
CORES=ROOT/'cores'
SYS=ROOT/'system'

def get(url,limit):
    with urllib.request.urlopen(url,timeout=60) as r:
        data=r.read(limit+1)
    if len(data)>limit: raise ValueError('archive trop grande')
    return data

def catalog(data):
    entries={}
    for line in data.decode().splitlines():
        m=re.fullmatch(r'\S+ ([0-9a-f]{8}) ([A-Za-z0-9_+-]+_libretro\.so)\.zip',line)
        if m: entries[m[2]]=int(m[1],16)
    return entries

def install(name,crc,data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info=z.getinfo(name)
        if info.CRC!=crc or info.file_size>600*1024**2: raise ValueError('taille ou CRC')
        if shutil.disk_usage(CORES).free<info.file_size+1024**3: raise OSError('espace insuffisant')
        with z.open(info) as src, tempfile.TemporaryDirectory(dir=CORES) as tmp:
            out=Path(tmp)/name
            with out.open('wb') as dst: shutil.copyfileobj(src,dst)
            with out.open('rb') as f: hdr=f.read(20)
            if hdr[:6]!=b'\x7fELF\x02\x01' or hdr[18:20]!=b'\x3e\x00': raise ValueError('ELF')
            out.replace(CORES/name)

def assets(data):
    if hashlib.sha256(data).hexdigest()!=DIGEST: raise ValueError('SHA256 PPSSPP')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for i in z.namelist():
            if not i.startswith('PPSSPP/') or '..' in Path(i).parts: raise ValueError(i)
        z.extractall(SYS)

def main():
    CORES.mkdir(parents=True,exist_ok=True)
    SYS.mkdir(parents=True,exist_ok=True)
    try:
        assets(get(ASSETS,32*1024**2))
        print('PG+ ressources PPSSPP OK')
    except Exception as e: print('PG+ erreur ressources',e)
    entries=catalog(get(BASE+'.index-extended',1024**2))
    if 'ppsspp_libretro.so' not in entries: raise ValueError('index incomplet')
    ok=0
    for name in sorted(entries,key=lambda x:(x!='ppsspp_libretro.so',x)):
        try:
            install(name,entries[name],get(BASE+name+'.zip',200*1024**2))
            ok+=1
            if ok%20==0 or name=='ppsspp_libretro.so': print('PG+ installé',name,ok)
        except Exception as e: print('PG+ échec',name,e)
    print('PG+ terminé',ok,'sur',len(entries))

if __name__=='__main__': main()
