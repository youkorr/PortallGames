"""Repository checks for the PortallRetro installer. No network, no Docker."""
import base64
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import unittest

here = Path(__file__).resolve().parent
repo = here.parents[1]
sys.path.insert(0, str(here))
import edition  # noqa: E402

SCRIPT = repo/'downloads/PortallRetro.sh'
UPDATE = repo/'downloads/PortallRetro-nettete.sh'
TRIAL = repo/'downloads/PortallRetro-essai-3images.sh'


def payload():
    text = SCRIPT.read_text()
    blob = text.split("<<'PG_FILES' | tar xzf - -C \"$tmp\"\n", 1)[1].split('\nPG_FILES\n', 1)[0]
    return tarfile.open(fileobj=io.BytesIO(base64.b64decode(blob)))


class Package(unittest.TestCase):
    def test_lists_match_edition(self):
        text = SCRIPT.read_text()
        cores = re.search(r"^cores='([^']+)'", text, re.M)[1].split()
        self.assertEqual(cores, list(edition.BUILDBOT))
        systems = set(re.search(r"^systems='([^']+)'", text, re.M)[1].split())
        with payload() as tar:
            library = tar.extractfile('library.py').read().decode()
        keys = set(re.findall(r'^    "(\w+)": \(', library, re.M))
        self.assertEqual(systems, keys)
        for name in edition.FORBIDDEN_CORES:
            self.assertNotIn(name, cores)

    def test_context(self):
        with payload() as tar:
            names = set(tar.getnames())
            dockerfile = tar.extractfile('Dockerfile').read().decode()
            probe = tar.extractfile('probe.py').read().decode()
            screens = {n: tar.extractfile(n).read().decode() for n in ('deck.py', 'ui.py', 'strings.txt', 'salon.py', 'cards.py', 'games.py')}
        for name in ('MENTIONS-LEGALES.md', 'LICENCES.md', 'edition.py', 'test_edition.py', 'install.py', 'menu.py', 'test_menu.py', 'test_window.py'):
            self.assertIn(name, names)
        self.assertNotIn('test_platforms.py', names)
        self.assertIn('FROM debian:13-slim', dockerfile)
        self.assertNotRegex(dockerfile, r'vita3k_libretro|xemu_libretro|xenia_edge_libretro')
        self.assertIn('len(cores)!=25 or len(SYSTEMS)!=29', probe)
        for name in ('deck.py', 'ui.py', 'salon.py'):
            self.assertIn('PortallRetro', screens[name])
            self.assertNotIn("'PortallGames',23", screens[name])
            self.assertNotIn('"PortallGames", 27', screens[name])
        self.assertIn('Copie tes propres jeux dans PortallRetro', screens['strings.txt'])
        self.assertIn('3e 00 d3 bf 3e 80 d3 bf', screens['cards.py'])
        self.assertIn("g>(100 if game.platform=='megadrive' else 165)", screens['games.py'])
        self.assertIn('from menu import Deck', screens['salon.py'])
        self.assertIn('self.view.navigate(self.lib,event)', screens['salon.py'])
        self.assertIn("'audio','still'", screens['salon.py'])
        self.assertIn('system/plex/IBMPlexSans-SemiBold.woff', dockerfile)
        self.assertNotIn('fonts-ibm-plex', dockerfile)
        self.assertIn('motionhelp|', screens['strings.txt'])
        for name in names:
            self.assertFalse(name.lower().endswith(('.bin', '.rif', '.zrif', '.pup', '.iso')), name)

    def test_any_docker_host(self):
        script = (here/'installer.sh').read_text()
        self.assertNotIn("fail 'Unraid requis.'", script)
        for text in ('PORTALLRETRO_DIR', 'network_mode: host', 'container_name: $app', 'oom_score_adj: 1000',
                     'read_only: true', 'cap_drop: [ALL]', '$roms:/roms:ro', 'chmod 600 "$folder/.env"', '${PG_SCREEN:?',
                     'aucun jeu, BIOS, clé ni licence de jeu inclus', 'docker compose up -d'):
            self.assertIn(text, script)

    def test_update(self):
        """The update makes a new tag only, checks the local image first, and leaves no file of another version."""
        for script, base, tag in (UPDATE, '1.0', 'nettete'), (TRIAL, 'nettete', 'essai-3images'):
            with self.subTest(tag):
                text = script.read_text()
                subprocess.run(['bash', '-n', str(script)], check=True)
                self.assertEqual(re.findall(r'docker image tag .*', text), ['docker image tag "$built" "$image"'])
                self.assertIn(f'base=portallretro:{base}\nimage=portallretro:{tag}\n', text)
                self.assertNotRegex(text, r'docker (rm|rmi|stop|kill|volume|system)|--privileged|curl')
                sums = dict(reversed(line.split('  ')) for line in text.split("<<'PG_SUMS'\n")[1].split('\nPG_SUMS\n')[0].splitlines())
                blob = text.split("<<'PG_FILES' | tar xzf - -C \"$tmp/image\"\n")[1].split('\nPG_FILES\n')[0]
                with tarfile.open(fileobj=io.BytesIO(base64.b64decode(blob))) as update, payload() as full:
                    for name in update.getnames():
                        self.assertEqual(update.extractfile(name).read(), full.extractfile(name).read(), name)
                    for name, digest in sums.items():
                        self.assertEqual(hashlib.sha256(full.extractfile(name).read()).hexdigest(), digest, name)
                    python = {n for n in full.getnames() if n.endswith('.py')} - {'install.py'}
                    self.assertEqual(python, set(sums) | {n for n in update.getnames() if n.endswith('.py')})

    def test_help(self):
        out = subprocess.run(['bash', str(SCRIPT)], capture_output=True, text=True, check=True).stdout
        self.assertIn('installer | preparer', out)
        self.assertIn('aucun jeu, BIOS', out)

    def test_reproducible(self):
        before = [f.read_bytes() for f in (SCRIPT, UPDATE, TRIAL)]
        subprocess.run([sys.executable, '-B', str(here/'package.py')], check=True)
        self.assertEqual(before, [f.read_bytes() for f in (SCRIPT, UPDATE, TRIAL)])


if __name__ == '__main__':
    unittest.main()
