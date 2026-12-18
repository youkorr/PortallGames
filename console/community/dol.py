"""Small original PowerPC test. Point both 640x240 interlaced fields at a green XFB."""
import struct

def card(wii):
    start=0x80004000
    header=bytearray(256)
    # Memory mapped VI at 0xcc002000. No IPL, ROM, SDK or game assets.
    words=[0x3c60cc00,0x60632000]  # lis/ori r3
    for reg,value in [(0x0c,0x00050016),(0x10,0x00040017),
                      (0x1c,0x00200000),(0x24,0x00200000),(0,0x0f060001)]:
        words.extend((0x3c800000|(value>>16),0x60840000|(value&0xffff),0x90830000|reg))
    words.extend([0x48000000, 0x7c13fba6 if wii else 0x60000000]) # loop, Wii HID4 marker
    text=struct.pack('>'+str(len(words))+'I',*words).ljust(96,b'\0')
    xfb=bytes((145,54,145,34))*(640*240//2)
    for off,n in ((0,256),(0x1c,256+len(text)),(0x48,start),(0x64,0x80200000),
                  (0x90,len(text)),(0xac,len(xfb)),(0xe0,start)):
        struct.pack_into('>I',header,off,n)
    return bytes(header)+text+xfb
