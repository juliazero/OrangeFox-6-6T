"""Check the exact expected release assets and their full checksums."""
import hashlib
import pathlib
import re
import sys

folder = pathlib.Path(sys.argv[1])
expected = {"OrangeFox-OP6xT.zip", "OrangeFox-OP6xT-4.9.img", "OrangeFox-OP6xT-4.19.img"}
entries = set()
for line in (folder / "SHA256SUMS").read_text().splitlines():
    match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
    if not match:
        raise SystemExit("Invalid SHA256SUMS entry")
    digest, name = match.groups()
    if name not in expected or name in entries:
        raise SystemExit(f"Unexpected or duplicate asset: {name}")
    path = folder / name
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise SystemExit(f"Missing or invalid asset: {name}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    if h.hexdigest() != digest:
        raise SystemExit(f"Checksum mismatch: {name}")
    entries.add(name)
    print(f"{name}: OK")
if entries != expected:
    raise SystemExit("Incomplete release manifest")
print("RELEASE_ASSETS_PASS")
