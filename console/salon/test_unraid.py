"""Simulate Tower in a temporary directory. Never run real Docker or libvirt."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent
DOCKER = '''#!/bin/bash
echo "$*" >> docker.calls
case "$1 $2" in
'info ') exit 0 ;;
'container inspect')
    name=${!#}
    if [[ $name == PortallGames-Plus ]]; then echo "${RUN:-true} portall-games:1.0-catalogue1"; exit; fi
    if [[ $name =~ ^[0-9a-f]{64}$ ]]; then
        [[ -z "$FAIL_BACKUP" ]] || exit 1
        echo '[{}]'; exit
    fi
    state=exited
    case "$name" in
        portall-games-gpu) label=one-preview2; state=running ;;
        portall-games-one) label=one-preview1 ;;
        portall-games-auto) label=other ;;
        portall-games-lakka) label="" ;;
        *) exit 1 ;;
    esac
    id=$(echo "$name"|sha256sum|cut -d' ' -f1)
    echo '[{"Id":"'$id'","Image":"sha256:abc","State":{"Status":"'$state'","Running":false},"Name":"/'$name'","HostConfig":{"ReadonlyRootfs":true,"Privileged":false},"Config":{"Labels":{"org.portall.owner":"'$label'"},"Env":["PANEL=local"]}}]'
    ;;
'image inspect') echo sha256:abc ;;
'container rm') echo "$*" >> removed ;;
*) exit 2 ;;
esac
'''
VIRSH = '''#!/bin/bash
echo "$*" >> virsh.calls
case "$1" in
list) echo "Home Assistant" ;;
domuuid)
    case "$2" in
       Portall-RetroArch) n=1 ;;
       Portall-Batocera) n=2 ;;
       Portall-Debian) n=3 ;;
       *) exit 1 ;;
    esac
    printf "%036d\\n" "$n" ;;
domstate) if [[ $2 == *2 ]]; then echo running; else echo 'shut off'; fi ;;
domblklist)
    if [[ $2 == *1 ]]; then echo 'sda /mnt/user/domains/Portall-RetroArch/lakka.img'; else echo 'vda /other/file'; fi ;;
dumpxml) echo "<domain><uuid>$3</uuid></domain>" ;;
undefine) echo "$*" >> removed ;;
*) exit 2 ;;
esac
'''
class MockTower(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for tag,contents in [('docker',DOCKER),('virsh',VIRSH)]:
            p=self.root/tag
            p.write_text(contents)
            p.chmod(0o700)
        code=(HERE/'unraid.sh').read_text().split('# BEGIN INSTALL')[0]
        self.script=code.replace('/etc/unraid-version','test-version').replace('/mnt/user/appdata/portall-games',str(self.root))
        (self.root/'test-version').touch()

    def run_script(self,action,**extra):
        return subprocess.run(['bash','-c',self.script+'\n'+action],cwd=self.root,capture_output=True,
             text=True,env={'PATH':str(self.root)+':/usr/bin:/bin',**extra})

    def test_inventory(self):
        run=self.run_script('inventory')
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse((self.root/'removed').exists())
        self.assertIn('arrêté portall-games-one',run.stdout)
        self.assertIn('éteinte Portall-RetroArch',run.stdout)
        self.assertNotIn('arrêté portall-games-gpu',run.stdout)

    def test_retire(self):
        import hashlib
        run=self.run_script('retire')
        self.assertEqual(run.returncode,0,run.stderr)
        ids={'container rm '+hashlib.sha256((name+'\n').encode()).hexdigest() for name in
             ('portall-games-one','portall-games-lakka')}
        self.assertEqual(set((self.root/'removed').read_text().splitlines()),ids|{'undefine '+'1'.zfill(36)})
        self.assertEqual(len(list(self.root.glob('retrait-*/Portall-*.xml'))),1)
        self.assertEqual(len(list(self.root.glob('retrait-*/*.json'))),2)
        self.assertNotIn('Home Assistant',(self.root/'virsh.calls').read_text())

    def test_block(self):
        for env in ({'FAIL_BACKUP':'1'},{'RUN':'false'}):
            self.assertNotEqual(self.run_script('retire',**env).returncode,0)
            self.assertFalse((self.root/'removed').exists())

if __name__=='__main__':
    unittest.main()
