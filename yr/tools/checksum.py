from pathlib import Path
import sys
p = Path(sys.argv[1])
rom = bytearray(p.read_bytes())
if len(rom) not in (1<<20,2<<20,4<<20) or len(rom)!=(1024 << rom[0x7fd7]):
    raise ValueError("Cartridge size does not match LoROM header")
rom[0x7fdc:0x7fe0] = bytes.fromhex('ffff0000')
checksum = sum(rom) & 65535
rom[0x7fdc:0x7fe0] = (checksum ^ 65535).to_bytes(2,'little') + checksum.to_bytes(2,'little')
p.write_bytes(rom)
