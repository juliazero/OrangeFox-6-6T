"""Check the exact expected release assets and their full checksums."""
import hashlib
import pathlib
import re
import sys
import zipfile
from release_version import Release, AUTHOR
from package_unified import split_image, INSTALLER

folder = pathlib.Path(sys.argv[1])
release = Release(sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else Release().version)
expected = set(release.assets)
actual = {p.name for p in folder.iterdir() if p.suffix in (".img", ".zip")}
if actual != expected:
    raise SystemExit(f"Unexpected or missing release files: {actual ^ expected}")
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
with zipfile.ZipFile(folder / release.zip_name) as archive:
    metadata = dict(line.split("=", 1) for line in archive.read("module.prop").decode().splitlines() if "=" in line)
    if (metadata.get("version"), metadata.get("versionCode"), metadata.get("author")) != (release.version, str(release.version_code), AUTHOR):
        raise SystemExit("Installer metadata does not match release")
    for entry in (INSTALLER, "op6xt-android-install.sh"):
        script = archive.read(entry).decode()
        if not all(line in script for line in release.banner):
            raise SystemExit(f"Release banner mismatch: {entry}")
    image = (folder / release.image_name("4.9")).read_bytes()
    if archive.read("recovery.img") != image:
        raise SystemExit("ZIP recovery image differs from 4.9 asset")
    if split_image(image)[2] != split_image((folder / release.image_name("4.19")).read_bytes())[2]:
        raise SystemExit("Recovery ramdisks differ")
print("RELEASE_ASSETS_PASS")
