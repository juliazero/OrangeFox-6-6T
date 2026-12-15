"""Verify the actual packed minui library matches the incremental build output."""
import gzip
import hashlib
import lzma
from pathlib import Path
import struct
import subprocess
import sys

def packed_minui(path):
    raw=Path(path).read_bytes()
    assert raw[:8]==b"ANDROID!",path
    kernel_size=struct.unpack_from("<I",raw,8)[0]
    ramdisk_size=struct.unpack_from("<I",raw,16)[0]
    page,version=struct.unpack_from("<II",raw,36)
    assert page==4096 and version in (0,1,2),path
    start=page+(kernel_size+page-1)//page*page
    compressed=raw[start:start+ramdisk_size]
    assert len(compressed)==ramdisk_size
    if compressed[:2]==b"\x1f\x8b":
        data=gzip.decompress(compressed)
    elif compressed[:4] in (bytes.fromhex("02214c18"), bytes.fromhex("04224d18")):
        data=subprocess.run(["lz4", "-d", "-c", "-"], input=compressed,
                            stdout=subprocess.PIPE, check=True).stdout
    else:
        data=lzma.decompress(compressed)
    pos=0
    while pos+110<=len(data):
        assert data[pos:pos+6] in (b"070701",b"070702"),(path,pos)
        size=int(data[pos+54:pos+62],16)
        n=int(data[pos+94:pos+102],16)
        assert n>0
        name=data[pos+110:pos+110+n-1].decode().removeprefix("./")
        pos=(pos+110+n+3)&~3
        assert pos+size<=len(data)
        if name=="system/lib64/libminuitwrp.so":
            return data[pos:pos+size]
        if name=="TRAILER!!!":
            break
        pos=(pos+size+3)&~3
    raise AssertionError(f"Missing libminuitwrp.so in {path}")

if __name__=="__main__":
    product=Path(sys.argv[1])
    expected=(product/"system/lib64/libminuitwrp.so").read_bytes()
    images=sorted(product.glob("OrangeFox*.img"))
    if (product/"boot.img").exists():
        images.append(product/"boot.img")
    assert images,"No recovery images to verify"
    for path in images:
        actual=packed_minui(path)
        assert actual==expected,f"Stale libminuitwrp in {path}: {hashlib.sha256(actual).hexdigest()} != {hashlib.sha256(expected).hexdigest()}"
        print("OP6XT_MINUI_PACKED_PASS",path.name,hashlib.sha256(actual).hexdigest())
