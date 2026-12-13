#!/usr/bin/env python3
"""Exercise the shared-storage modes under a private installer umask."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from package_unified import normalize_addon_permissions

NAMES = ("Magisk.zip", "uninstall.zip", "APatch.zip", "APatch-uninstall.zip")
owner = 'chown -R "media_rw:media_rw" "$internal_SD/Fox"'
recovery = normalize_addon_permissions(owner)
android = Path(__file__).with_name("unified-android-install.sh").read_text()
android = android[android.index("for name in Magisk.zip"):android.index("# Reject any change in OTA state")]

def mode(path):
    return stat.S_IMODE(path.stat().st_mode)

with tempfile.TemporaryDirectory(prefix="fox-addon-modes-") as tmp:
    media = Path(tmp) / "media"
    addons = media / "Fox/FoxFiles"
    addons.mkdir(parents=True)
    settings = media / "Fox/.foxs"
    settings.touch(mode=0o600)
    for name in NAMES:
        f = addons / name
        f.write_bytes(name.encode())
        f.chmod(0o600)
    env = dict(os.environ, internal_SD=str(media), media=str(media), work=str(Path(tmp)/"work"), log=str(Path(tmp)/"log"))
    prelude = 'set -eu; umask 077; chown() { :; }; abort() { echo "$*" >&2; exit 1; }; fail() { abort "$@"; }; restorecon() { :; };\n'
    subprocess.run(["bash", "-c", prelude + recovery], env=env, check=True)
    for name in NAMES:
        assert mode(addons / name) == 0o664
        assert (addons / name).read_bytes() == name.encode()
    assert mode(settings) == 0o600
    source = Path(env["work"]) / "sdcard/Fox/FoxFiles"
    source.mkdir(parents=True)
    for name in NAMES:
        (source / name).write_bytes(name.encode())
        (addons / name).chmod(0o600)
    subprocess.run(["bash", "-c", prelude + android], env=env, check=True)
    for name in NAMES:
        assert mode(addons / name) == 0o664
        assert (addons / name).read_bytes() == name.encode()
    assert mode(settings) == 0o600
    assert not list(addons.glob(".orangefox-addon.*"))
    # Reject unexpected symlinks, never chmod their targets.
    (addons / NAMES[0]).unlink()
    (addons / NAMES[0]).symlink_to(settings)
    assert subprocess.run(["bash", "-c", prelude + recovery], env=env).returncode != 0
    assert mode(settings) == 0o600
print("SHARED_ADDON_PERMISSIONS_PASS")
