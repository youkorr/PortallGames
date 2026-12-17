from pathlib import Path
import tempfile,tarfile,shutil,gzip,base64
import xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[1]
debian=root/'debian'
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)
    xml=(debian/'vm.xml').read_text().replace('Portall-Debian','Portall-Debian-Plus')
    xml=xml.replace('  <devices>',"""  <devices>
    <filesystem type='mount' accessmode='passthrough'>
      <driver type='path'/>
      <source dir='/mnt/user/PortallGames/roms'/>
      <target dir='pgroms'/>
      <readonly/>
    </filesystem>""")
    ET.fromstring(xml)
    (out/'vm.xml').write_text(xml)
    with tarfile.open(root/'downloads/Debian-Tower-test1.tgz') as f:
        guest=f.extractfile('user-data').read().decode()
    assert 'pg-pad.py' in guest
    guest=guest.replace('libretro-nestopia python3','libretro-nestopia ca-certificates python3')
    guest=guest.replace('/usr/lib/x86_64-linux-gnu/libretro"','/home/player/.config/retroarch/cores"\nsystem_directory = "/home/player/.config/retroarch/system"')
    guest=guest.replace('chmod +x /usr/local/bin/pg-display','''install -d -o player -g player "$home/.config/retroarch/cores" "$home/.config/retroarch/system" "$home/roms/Unraid"
ln -sf /usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so "$home/.config/retroarch/cores/nestopia_libretro.so"
echo 'pgroms /home/player/roms/Unraid 9p trans=virtio,version=9p2000.L,ro,nosuid,nodev,noexec,nofail 0 0' >>/etc/fstab
modprobe 9pnet_virtio || true
mount /home/player/roms/Unraid && echo 'PG+ partage OK' >/dev/ttyS0 || echo 'PG+ erreur partage' >/dev/ttyS0
chmod +x /usr/local/bin/pg-display''')
    raw=base64.b64encode(gzip.compress((root/'plus/cores.py').read_bytes(),mtime=0)).decode()
    guest+='\necho '+raw+' | base64 -d | gzip -dc >/usr/local/bin/pg-cores.py\nrunuser -u player -- env HOME=/home/player python3 -u /usr/local/bin/pg-cores.py >/dev/ttyS0 2>&1\n'
    assert 'pgroms' in guest and 'system_directory' in guest and 'ca-certificates' in guest
    (out/'user-data').write_text(guest)
    script=(debian/'install.sh').read_text()
    script=script[script.index('  for tool in'):script.index('  virsh define')].replace('12G','24G').replace('13631488','26214400').replace('13 Gio','25 Gio').replace('portall-debian-01','portall-debian-plus').replace(' || docker inspect "$name" >/dev/null 2>&1','').replace('Si complète utiliser bash install.sh start','Relancer la VM existante depuis Unraid')
    (out/'install.sh').write_text((root/'plus/pre.sh').read_text()+script+'''
virsh define --validate vm.xml
virsh start "$vm"
echo "Suivi de l’installation"
echo "tail -f $dir/boot.log"
''')
    with tarfile.open(root/'downloads/Portall-Plus-01.tgz','w:gz') as f:
        for path in out.iterdir(): f.add(path,arcname=path.name)
