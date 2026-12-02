"""Validate generated recovery boot images before artifact upload."""
import pathlib
import struct
import sys
import zlib

directory = pathlib.Path(sys.argv[1])
expected = sys.argv[2]
images = [directory / sys.argv[4]] if len(sys.argv) == 5 and sys.argv[3] == "--only" else list(directory.glob("*.img"))
assert images, f"No images in {directory}"
for path in images:
    b = path.read_bytes()
    assert b[:8] == b"ANDROID!", path
    assert len(b) <= 64 * 1024 * 1024, path
    size, _, _, _, _, _, _, page, version = struct.unpack_from("<9I", b, 8)
    assert version == 1 and page == 4096, path
    assert 0 < size <= len(b) - page, path
    kernel = b[page:page + size]
    raw = zlib.decompressobj(31).decompress(kernel)
    marker = b"4.9.337" if expected == "4.9" else b"4.19.325"
    assert marker in raw, (path, expected)
    print(path, len(b), expected)
