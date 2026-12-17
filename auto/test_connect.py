import unittest
from unittest.mock import patch
import connect

class Discovery(unittest.TestCase):
    def test_change(self):
        with patch('connect.socket.socket') as sock:
            recv=sock.return_value.__enter__.return_value.recvfrom
            recv.side_effect=[
                (b'PG1 PAD DEADBEEF 5011',('192.168.1.7',3000)),
                (b'PG1 PAD 1234ABCD 5011',('192.168.1.18',4000)),
                (b'PG1 PAD 1234ABCD 5015',('10.0.1.9',3000))]
            self.assertEqual(connect.discover('1234ABCD'),('192.168.1.18',5011))
            self.assertEqual(connect.discover('1234ABCD'),('10.0.1.9',5015))
    def test_bad(self):
        for addr in ('00000000','1.2.3.4:5011','127.0.0.1:5011','192.168.1.18:22','bad'):
            with self.assertRaises(ValueError):
                connect.config(addr)
        for msg in (b'PG1 PAD 1234ABCD 5010',b'PG1 PAD 1234ABCD 5020',b'PG1 PAD 1234ABCD 5011 extra'):
            self.assertIsNone(connect.parse(msg,'10.0.0.1','1234ABCD'))
    def test_manual(self):
        for port in (5010,5011,5019):
            self.assertEqual(connect.config('172.16.0.3:'+str(port)),('172.16.0.3',port))
if __name__=='__main__':
    unittest.main()
