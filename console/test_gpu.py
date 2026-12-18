import os
import unittest
import app
import retro


class Render(unittest.TestCase):
    def test_device(self):
        fd = os.open("/dev/zero",os.O_RDONLY)
        try:
            self.assertTrue(retro.using_render_node(os.getpid(),"/dev/zero"))
            self.assertFalse(retro.using_render_node(os.getpid(),__file__))
        finally:
            os.close(fd)

    def test_command(self):
        self.assertEqual(retro.launcher("cpu"),["retroarch"])
        self.assertEqual(retro.launcher("intel"),retro.launcher("egl-test"))
        self.assertIn("egl0",retro.launcher("intel"))
        self.assertRaises(ValueError,retro.launcher,"anything")

    def test_fps(self):
        for limit in (30,45,60):
            self.assertAlmostEqual(app.next_frame(1,app.fps_limit(str(limit))),1+1/limit)
        self.assertEqual(app.next_frame(1,0),1)
        self.assertRaises(ValueError,app.fps_limit,"999")


if __name__=="__main__":
    unittest.main()
