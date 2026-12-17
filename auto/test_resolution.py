import io,struct,unittest
import bridge as b
from PIL import Image

class Resolution(unittest.TestCase):
    def test_change(self):
        src=Image.new("RGB",(1024,600),"white")
        for w,h in [(1024,600),(1280,720),(480,320),(800,480),(1024,600)]:
            self.assertEqual(b.negotiate(struct.pack("<3sHH",b"PG2",w,h)),"launcher")
            for bar in (False,True):
                out=b.compose(src,False,bar)
                self.assertEqual(out.size,(w,h))
                packet=b.frame_packet(out,b.region(None,out),0)
                self.assertEqual(struct.unpack_from('<HH',packet,8),(w,h))
                self.assertEqual(Image.open(io.BytesIO(packet[16:])).size,(w,h))
            for i,(bit,_) in enumerate(b.BAR):
                self.assertEqual(b.touches(struct.pack("<BHH",1,(2*i+1)*w//20,h-1)),1<<bit)
            self.assertEqual(b.touches(struct.pack("<BHH",1,w-1,1)),1<<31)
        self.assertEqual(b.negotiate(bytes([83,1,67,16,65,48,0])),'legacy')
        self.assertEqual((b.NATIVE,b.WIDTH,b.HEIGHT,b.DELTA),b.LEGACY)
    def test_invalid(self):
        for msg in (b'PG2',bytes(7),b'PG2'+bytes(4),b'PG2'+bytes([255])*4):
            with self.assertRaises(ValueError):
                b.negotiate(msg)
if __name__=='__main__':
    unittest.main()
