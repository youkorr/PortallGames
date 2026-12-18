"""Original diagnostic cartridges. No commercial content, firmware or vendor logos."""
import struct

def gb(color):
    data=bytearray(32768)
    data[0x100:0x104]=bytes.fromhex('00 c3 50 01')
    data[0x134:0x13b]=b'PG TEST'
    data[0x143]=128 if color else 0
    data[0x14d]=(-sum(data[0x134:0x14d])-25)&255
    # Disable LCD in VBlank. Set background colour 0, enable LCD, idle.
    set_bg='3e 80 e0 68 3e e0 e0 69 3e 03 e0 69' if color else '3e 55 e0 47'
    code=bytes.fromhex('f3 f0 44 fe 90 38 fa af e0 40 '+set_bg+' 3e 91 e0 40 18 fe')
    data[0x150:0x150+len(code)]=code
    return data

def gba():
    data=bytearray(65536)
    struct.pack_into('<I',data,0,0xea00002e) # b 0xc0
    data[0xa0:0xb2]=b'PORTALL CARDPGAA01'
    data[0xb2]=0x96
    data[0xbd]=(-sum(data[0xa0:0xbd])-0x19)&255
    # ARM. Write green to backdrop colour 0 in palette RAM.
    struct.pack_into('<7I',data,0xc0,0xe3a00301,0xe3a01000,0xe1c010b0,
                     0xe3a00405,0xe3a01e3e,0xe1c010b0,0xeafffffe)
    return data

def snes():
    data=bytearray(32768)
    # 65C816. Force blank, write CGRAM 0 and unblank at full brightness.
    code=bytes.fromhex('78 a9 80 8d 00 21 a9 00 8d 21 21 a9 e0 8d 22 21 a9 03 8d 22 21 a9 0f 8d 00 21 80 fe')
    data[:len(code)]=code
    data[0x7fc0:0x7fd5]=b'PORTALL CARD'.ljust(21)
    data[0x7fd5:0x7fdc]=bytes((0x20,0,5,0,1,1,0))
    data[0x7ffc:0x7ffe]=b'\x00\x80'
    check=(sum(data)+510)&65535
    struct.pack_into('<HH',data,0x7fdc,65535-check,check)
    return data

def sega8(handheld):
    data=bytearray(32768)
    # Z80. Enable mode 4, set the palette and backdrop.
    code=bytearray([0xf3])
    def out(value,port=0xbf):
        code.extend((0x3e,value,0xd3,port))
    for value in (4,0x80,0x40,0x81,0,0x87,0,0xc0):
        out(value)
    for i in range(32):
        out(0xf0 if handheld else 0x0c,0xbe)
        if handheld:
            out(0,0xbe)
    code.extend((0x18,0xfe))
    data[:len(code)]=code
    data[0x7ff0:0x7ff8]=b'TMR SEGA'
    data[0x7fff]=0x6c if handheld else 0x4c
    return data

def md():
    data=bytearray(131072)
    struct.pack_into('>II',data,0,0x00fffe00,0x200)
    data[0x100:0x110]=b'SEGA MEGA DRIVE '
    data[0x1f0:0x1f3]=b'JUE'
    # 68000. Enable video and write CRAM colour 0.
    code=bytes.fromhex('33fc 8004 00c00004 33fc 8174 00c00004 33fc 8700 00c00004 23fc c0000000 00c00004 33fc 00e0 00c00000 60fe')
    data[0x200:0x200+len(code)]=code
    return data

CARDS={'gb':('gb',lambda:gb(False)),'gbc':('gbc',lambda:gb(True)),
       'gba':('gba',gba),'snes':('sfc',snes),'mastersystem':('sms',lambda:sega8(False)),
       'gamegear':('gg',lambda:sega8(True)),'megadrive':('md',md)}

def nds():
    data=bytearray(0x20000)
    data[:16]=b'PG TEST     PGTE'
    struct.pack_into('<8I',data,32,0x4000,0x02000000,0x02000000,64,0x8000,0x02300000,0x02300000,4)
    struct.pack_into('<2I',data,128,len(data),512)
    # ARM9, select 2-D video for both screens. Write green backdrop colour.
    struct.pack_into('<14I',data,0x4000,0xe3a00301,0xe3a0100f,0xe5801304,
                     0xe3a01801,0xe5801000,0xe2800a01,0xe5801000,
                     0xe3a00405,0xe3a01e3e,0xe1c010b0,0xe2800b01,0xe1c010b0,0xeafffffe,0)
    struct.pack_into('<I',data,0x8000,0xeafffffe)
    crc=65535
    for v in data[:350]:
        crc^=v
        for bit in range(8):
            crc=(crc>>1)^(0xa001 if crc&1 else 0)
    struct.pack_into('<H',data,350,crc)
    return data

def sg():
    data=bytearray(32768)
    code=bytes.fromhex('f3 3e 02 d3 bf 3e 87 d3 bf 3e 40 d3 bf 3e 81 d3 bf 18 fe')
    data[:len(code)]=code
    return data

def psx():
    data=bytearray(4096)
    data[0:8]=b'PS-X EXE'
    struct.pack_into('<4I',data,0x10,0x80010000,0,0x80010000,2048)
    struct.pack_into('<I',data,0x30,0x801fff00)
    words=[0x3c081f80]
    def gpu(reg,v):
        words.extend([0x3c090000|(v>>16),0x35290000|(v&65535),0xad091810+reg*4])
    for v in [0,0x03000000,0x05000000,0x06c60260,0x07042018,0x08000001]:
        gpu(1,v)
    for v in [0x0200ff00,0,0x00f00140]:
        gpu(0,v)
    words.extend([0x1000ffff,0])
    struct.pack_into('<%dI'%len(words),data,2048,*words)
    return data

CARDS.update({'nds':('nds',nds),'sg1000':('sg',sg),'psx':('exe',psx)})
