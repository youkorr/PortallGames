"""The speed test's server side, with a screen of our own on this machine's network."""
import io
import socket
import struct
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import salon
import speed


class Speed(unittest.TestCase):
    def setUp(self):
        with socket.create_server(('127.0.0.1',0)) as listener:
            self.screen=socket.create_connection(listener.getsockname(),3)
            self.server,_=listener.accept()
        self.addCleanup(self.server.close)
        self.addCleanup(self.screen.close)
        self.out=io.StringIO()
        self.books=None                         # a test touches neither the games nor the covers
        self.thread=threading.Thread(target=self.serve,daemon=True)
        self.thread.start()

    def serve(self):
        with redirect_stdout(self.out):
            salon.serve(self.server,self.books,self.books)

    def read(self,n):
        data=b''
        while len(data)<n:
            part=self.screen.recv(n-len(data))
            self.assertTrue(part)
            data+=part
        return data

    def ask(self,letter,value=0):
        self.screen.sendall(speed.ASK.pack(letter,value))

    def hello(self):
        self.screen.sendall(b'PGT\x01\0\0\0')
        self.assertEqual(speed.ASK.unpack(self.read(8)),(b'G',1))

    def blocks(self):
        """Bytes of the blocks up to the empty one."""
        count=0
        while size:=struct.unpack('<I',self.read(4))[0]:
            self.read(size)
            count+=size
        return count

    def over(self):
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        return self.out.getvalue()

    def test_a_whole_test(self):
        self.hello()
        for n in (7,8):
            self.ask(b'E',n)
            self.assertEqual(speed.ASK.unpack(self.read(8)),(b'E',n))
        self.ask(b'D',300)
        start=time.monotonic()
        self.assertGreater(self.blocks(),1<<20)
        self.assertTrue(.25<time.monotonic()-start<1.5)
        self.ask(b'U')                          # 8 Mbit/s for two seconds: the first is not counted
        start=time.monotonic()
        for i in range(200):
            self.screen.sendall(struct.pack('<I',10000)+bytes(10000))
            time.sleep(max(0,start+(i+1)/100-time.monotonic()))
        self.screen.sendall(bytes(4))
        letter,rate=speed.ASK.unpack(self.read(8))
        self.assertEqual(letter,b'U')
        self.assertTrue(7e6<rate<9e6,rate)
        self.ask(b'E',9)                        # and nothing was left behind
        self.assertEqual(speed.ASK.unpack(self.read(8)),(b'E',9))
        data=speed.RESULT.pack(33456,31000,41,310,24900,12400,90,800,-48,13)
        self.ask(b'R',len(data))
        self.screen.sendall(data)
        self.screen.shutdown(socket.SHUT_WR)
        text=self.over()
        self.assertIn("sans le son : vers l'écran 33.5 Mbit/s, depuis l'écran 31.0, délai 4.1 ms (au pire 31)",text)
        self.assertIn("avec le son Bluetooth : vers l'écran 24.9 Mbit/s, depuis l'écran 12.4, délai 9.0 ms (au pire 80)",text)
        self.assertIn('Wi-Fi -48 dBm, canal 13 • paquets renvoyés 0.0 %\n',text)
        self.assertEqual(text.count('\n'),1)

    def test_the_page_closed_is_the_end(self):
        self.hello()
        self.screen.close()
        self.assertEqual(self.over(),'')

    def test_a_screen_that_leaves_in_the_middle(self):
        self.hello()
        self.ask(b'D',10000)
        self.read(1000)
        self.screen.close()
        self.assertIn('interrompu',self.over())

    def test_no_measure_goes_on_for_ever(self):
        self.hello()
        with patch('speed.LONGEST',.2):
            self.ask(b'D',0xffffffff)
            start=time.monotonic()
            self.blocks()
            self.assertLess(time.monotonic()-start,2)

    def test_nothing_else_is_taken(self):
        for i,data in enumerate((speed.ASK.pack(b'X',1),speed.ASK.pack(b'R',5000),speed.ASK.pack(b'U',0)+struct.pack('<I',1<<30))):
            with self.subTest(data=data):
                if i:
                    self.setUp()
                self.hello()
                self.screen.sendall(data)
                self.assertIn('interrompu',self.over())


class Report(unittest.TestCase):
    def test_what_was_not_measured_is_not_said(self):
        text=speed.report(speed.RESULT.pack(33456,31000,41,310,0,0,0,0,-48,13),[.8])
        self.assertNotIn('avec le son',text)
        self.assertIn('renvoyés 0.8 %',text)


if __name__=='__main__':
    unittest.main()
