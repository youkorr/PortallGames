"""Use the published script's actual downloader with synthetic local nightlies."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile


class Download(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name)
        (self.path/'inputs').mkdir()
        script = (Path(__file__).resolve().parents[2]/'downloads/Portall-Community.sh').read_text()
        self.shell = script[script.index('refresh_index(){'):script.index('for core in vita3k xemu')]
        for n in (1,2):
            rows = []
            for name in ('vita3k','xemu'):
                with zipfile.ZipFile(self.path/f'{name}.{n}.zip','w') as archive:
                    archive.writestr(name+'_libretro.so',bytes([n])*32)
                    crc = archive.infolist()[0].CRC
                rows.append(f'2026-12-18 {crc:08x} {name}_libretro.so.zip\n')
            (self.path/f'index.{n}').write_text(''.join(rows))

    def attempt(self,case):
        fake = r"""
set -eu
fail(){ echo "$*" >&2; exit 1; }
sleep(){ :; }
tmp=$PWD
lib=https://example.invalid/latest
generation=1
get(){
    echo "$2" >> calls
    case "$2" in
        latest) cp "index.$generation" inputs/latest ;;
        vita3k.zip) cp vita3k.1.zip inputs/vita3k.zip ;;
        xemu.zip)
            if [[ $1 == *'latest/'* && $case == changing ]]; then generation=2; fi
            cp xemu.2.zip inputs/xemu.zip ;;
        *) exit 2 ;;
    esac
}
"""
        result = subprocess.run(['bash','-c','case=$1\n'+fake+self.shell+
                                 '\ndownload_core vita3k\ndownload_core xemu\n','test',case],
                                cwd=self.path,text=True,capture_output=True,timeout=5)
        return result,(self.path/'inputs/index').read_text().splitlines(),(self.path/'calls').read_text().splitlines()

    def test_new_index_preserves_earlier_row(self):
        result,rows,calls = self.attempt('changing')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(rows,[(self.path/'index.1').read_text().splitlines()[0],
                               (self.path/'index.2').read_text().splitlines()[1]])
        self.assertEqual(calls,['latest','vita3k.zip','xemu.zip','latest'])

    def test_unpublished_archive_never_accepted(self):
        result,rows,calls = self.attempt('stale')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Archive et index',result.stderr)
        self.assertEqual(len(rows),1)
        self.assertEqual(calls.count('xemu.zip'),4)


if __name__ == '__main__':
    unittest.main()
