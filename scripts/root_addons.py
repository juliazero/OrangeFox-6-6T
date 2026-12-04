#!/usr/bin/env python3
"""Pinned official root add-ons; do not install root or modify the boot image."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

ASSETS = {
    "magisk": {
        "filename": "Magisk-v31.1.apk",
        "url": "https://github.com/topjohnwu/Magisk/releases/download/v31.1/Magisk-v31.1.apk",
        "size": 10679283,
        "sha256": "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7",
        "files": ("assets/util_functions.sh", "assets/uninstaller.sh", "lib/arm64-v8a/libmagiskboot.so"),
        "version": "31.1",
        "entries": ("Magisk.zip", "uninstall.zip"),
    },
    "apatch": {
        "filename": "APatch-11289.apk",
        "url": "https://github.com/bmax121/APatch/releases/download/11289/APatch_11289_e5b8618_HEAD-release-signed.apk",
        "size": 6458460,
        "sha256": "2e5804eaa4c7d90172fc0daedc313175935c13e7047eab09d7ce007cfde470b7",
        "files": ("assets/InstallAP.sh", "assets/UninstallAP.sh", "assets/kpimg", "lib/arm64-v8a/libkptools.so"),
        "version": "11289",
        "entries": ("APatch.zip", "APatch-uninstall.zip"),
    },
}
PREFIX = "sdcard/Fox/FoxFiles/"
REQUIRED = ("META-INF/com/google/android/update-binary", "META-INF/com/google/android/updater-script")

def validate(path, spec):
    if path.stat().st_size != spec["size"] or hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
        raise ValueError(f"{path}: does not match pinned official release")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or not set(REQUIRED + spec["files"]).issubset(z.namelist()):
            raise ValueError(f"{path}: invalid recovery installer")
        if spec is ASSETS["magisk"] and "MAGISK_VER='31.1'" not in z.read("assets/util_functions.sh").decode().splitlines():
            raise ValueError("Unexpected Magisk version")
        if spec is ASSETS["apatch"]:
            installer = z.read(REQUIRED[0])
            if b"uninstall" not in installer or b"InstallAP.sh" not in installer or b"UninstallAP.sh" not in installer:
                raise ValueError("APatch install/uninstall dispatch unavailable")
    return path

def stage(cache, source=None):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    paths = {}
    for key, spec in ASSETS.items():
        dest = cache / spec["filename"]
        if not dest.exists():
            with tempfile.NamedTemporaryFile(prefix=".root-addon-", dir=cache, delete=False) as f:
                tmp = Path(f.name)
                try:
                    if source is not None:
                        with (Path(source) / spec["filename"]).open("rb") as stream:
                            shutil.copyfileobj(stream, f)
                    else:
                        req = urllib.request.Request(spec["url"], headers={"User-Agent": "OrangeFox-OP6xT"})
                        with urllib.request.urlopen(req, timeout=60) as stream:
                            shutil.copyfileobj(stream, f)
                    f.close()
                    validate(tmp, spec)
                    tmp.replace(dest)
                finally:
                    if tmp.exists():
                        tmp.unlink()
        paths[key] = validate(dest, spec)
    return paths

def entries(paths):
    return {PREFIX + name: paths[key] for key, spec in ASSETS.items() for name in spec["entries"]}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("--source", type=Path)
    a = p.parse_args()
    for key, path in stage(a.cache, a.source).items():
        print(f"{key}: {path} (verified)")
