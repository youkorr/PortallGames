"""What a game's picture is made of: its JPEG tables, and the filter for consoles of few pixels."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from PIL import Image
import app
import edges
import retro
import transport


def game(quality, steps=None, size=(320, 240)):
    """A picture with edges, a sky and grain, as a game's packet: its JPEG."""
    im = Image.linear_gradient('L').resize(size).convert('RGB')
    im.paste(Image.effect_noise((size[0], size[1]//3), 40).convert('RGB'), (0, size[1]*2//3))
    im.paste('yellow', (60, 40, 120, 90))
    im.info['pg_subsampling'] = 1
    return app.picture(im, 1, quality, True, steps)[16:]


class Tables(unittest.TestCase):
    def test_every_quality_has_tables_the_board_can_read(self):
        order = sorted(range(64), key=lambda k: (k//8+k % 8, k//8 if (k//8+k % 8) % 2 else k % 8))
        for quality in range(15, 79):
            for table in transport.tables(quality):
                self.assertEqual(len(table), 64)
                self.assertGreaterEqual(min(table), 1)
                self.assertLessEqual(max(table), 255)
        jpeg, seen, at = game(25, transport.tables(25)), [], 2
        while jpeg[at+1] != 0xda:                               # up to the picture itself
            length = int.from_bytes(jpeg[at+2:at+4], 'big')
            if jpeg[at+1] == 0xdb:
                for n in range(at+4, at+2+length, 65):
                    self.assertEqual(jpeg[n] >> 4, 0)           # 8 bits
                    seen.append(list(jpeg[n+1:n+65]))
            at += 2+length
        self.assertEqual(seen, [[table[k] for k in order] for table in transport.tables(25)])

    def test_a_finer_quality_weighs_more_and_less_than_usual(self):
        weights = [len(game(q, transport.tables(q))) for q in (18, 25, 35, 45, 60)]
        self.assertEqual(weights, sorted(weights))
        for q in (18, 25, 35, 45):
            self.assertLess(len(game(q, transport.tables(q))), .95*len(game(q)))

    def test_light_pictures_have_the_usual_tables(self):
        usual = Image.open(io.BytesIO(game(78))).quantization
        self.assertEqual(transport.tables(78), [list(usual[0]), list(usual[1])])

    def test_a_picture_too_heavy_for_a_packet_is_made_again(self):
        real = Image.Image.save

        def save(im, out, *args, **options):
            real(im, out, *args, **options)
            if 'qtables' in options:
                out.write(bytes(1 << 20))
        with patch.object(Image.Image, 'save', save):
            self.assertLess(len(game(25, transport.tables(25))), 1 << 18)


class Filter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)

    def start(self, core, platform, sharp=True, render='intel'):
        """The command and the settings a game starts with."""
        r = object.__new__(retro.Retro)
        r.data = r.folder = self.data
        r.size, r.conn, r.name, r.pad = (1024, 600), 1, ':9', Mock(fileno=lambda: 0)
        r.sharp, r.sound_env = sharp, {}
        r.keys = r.hotkey = Mock()
        rom = Mock(platform=platform, engine='')
        rom.core.name = core+'_libretro.so'
        with patch('retro.subprocess.Popen') as run, patch.dict(os.environ, PG_RENDER=render, PG_EDGES=''), redirect_stdout(io.StringIO()) as out:
            r.start(rom)
        self.assertEqual('contours lissés' in out.getvalue(), r.filtered)
        return r, run.call_args[0][0], (self.data/'retroarch.cfg').read_text()

    def test_which_games_get_it(self):
        for core, platform, sharp, render, expect, smooth in [
                ('yabause', 'saturn', True, 'intel', True, False), ('nestopia', 'nes', True, 'intel', True, False),
                ('yabause', 'saturn', False, 'intel', False, False), ('yabause', 'saturn', True, 'cpu', False, True),
                ('dolphin', 'wii', True, 'intel', False, True), ('dolphin', 'wii', False, 'intel', False, False),
                ('ppsspp', 'psp', True, 'intel', False, True), ('rpcs3', 'ps3', True, 'intel', False, True)]:
            r, command, cfg = self.start(core, platform, sharp, render)
            self.assertIn(f'video_smooth = "{str(smooth).lower()}"', cfg, core)
            self.assertEqual((r.filtered, r.smooth), (expect, expect), core)
            self.assertEqual('--set-shader' in command, expect, core)
            self.assertEqual('video_shader_enable = "true"' in cfg, expect, core)
            self.assertEqual('video_font_enable = "false"' in cfg, expect, core)    # no word of RetroArch's when it is switched
            if expect:
                preset = Path(command[command.index('--set-shader')+1])
                self.assertIn('shader0 = "edges.glsl"', preset.read_text())
                self.assertEqual((preset.parent/'edges.glsl').read_text(), edges.SHADER)

    def test_it_goes_away_and_comes_back_during_a_game(self):
        r, _, _ = self.start('yabause', 'saturn')
        r.show_filter(True, 1)
        r.hotkey.assert_not_called()
        for wanted, at in ((False, 2), (True, 5)):
            r.hotkey.reset_mock()
            r.show_filter(wanted, at)
            r.show_filter(wanted, at+.05)
            self.assertEqual([c[0][1] for c in r.hotkey.call_args_list], [True])
            r.show_filter(wanted, at+.12)
            r.show_filter(wanted, at+1)
            self.assertEqual([c[0][1] for c in r.hotkey.call_args_list], [True, False])
        plain, _, _ = self.start('ppsspp', 'psp')
        plain.show_filter(False, 9)
        plain.hotkey.assert_not_called()

    def test_the_word_for_a_comparison(self):
        rule = self.data/'rule'
        with patch('transport.RHYTHM', rule):
            for text, plain, letter, held in [('', False, '', False), ('image B', True, 'B', False), ('A', False, 'A', False),
                                              ('1 image', True, '', True), ('12 20 image C', True, 'C', False)]:
                rule.write_text(text)
                s = transport.Shutter(None, 60, 0)
                self.assertEqual((s.plain, s.letter, s.held, s.rule), (plain, letter, held, transport.RULE), text)
                self.assertEqual(' image=avant' in s.note(), plain)
                self.assertEqual((s.part, s.least), transport.EARLIER['image'] if plain else (transport.SHARE, transport.LEAST))
            for text, letter in ('reserve', ''), ('reserve B', 'B'):
                rule.write_text(text)
                s = transport.Shutter(None, 60, 0)
                self.assertEqual((s.plain, s.letter, s.held, s.rule), (False, letter, False, transport.RULE), text)
                self.assertEqual((s.part, s.least, s.note()), (*transport.EARLIER['reserve'], ' reserve=avant'))


if __name__ == '__main__':
    unittest.main()
