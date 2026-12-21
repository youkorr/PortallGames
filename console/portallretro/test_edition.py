"""PortallRetro public edition: catalogue and licence checks, without games or network."""
from pathlib import Path
import unittest

import edition
from library import APP, SYSTEMS


class Edition(unittest.TestCase):
    def test_catalogue(self):
        for key in edition.EXCLUDED:
            self.assertNotIn(key, SYSTEMS)
        for key, core in edition.REPLACED.items():
            self.assertEqual(SYSTEMS[key][1], core)
        self.assertEqual(len(SYSTEMS), 29)
        for key, row in edition.ADDED.items():
            self.assertEqual(SYSTEMS[key], row)

    def test_licences(self):
        cores = {core for _, core, _ in SYSTEMS.values()} | {'play'}
        for core in cores:
            self.assertNotIn(core, edition.FORBIDDEN_CORES)
            licence = edition.LICENCES[core]
            self.assertNotIn('commercial', licence.lower())
        self.assertLessEqual(set(edition.BUILDBOT), set(edition.LICENCES))

    def test_notice(self):
        notice = (APP/'MENTIONS-LEGALES.md').read_text()
        self.assertIn('Il ne fournit aucun jeu, BIOS', notice)
        self.assertTrue((APP/'LICENCES.md').is_file())

    @unittest.skipUnless(Path('/opt/pg/pad').is_dir() and APP == Path('/opt/pg'), 'image PortallRetro seulement')
    def test_image(self):
        present = {p.name for p in (APP/'pad').glob('*_libretro.so')}
        for _, core, _ in SYSTEMS.values():
            self.assertIn(core+'_libretro.so', present)
        for core in edition.FORBIDDEN_CORES:
            self.assertNotIn(core+'_libretro.so', present)
            self.assertFalse((APP/(core+'_libretro.so')).exists())


if __name__ == '__main__':
    unittest.main()
