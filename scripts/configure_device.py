"""Materialize a device-specific recovery tree from the shared OP6 series tree."""
import pathlib
import sys
import shutil
import hashlib

root = pathlib.Path(sys.argv[1])
device = sys.argv[2]
assert device in ("fajita", "enchilada")
kernel = sys.argv[3]
hashes = {
    "4.9": "b6e42896347f2d3636c510e6e9226c5d9da99029e8f2abc0dddeb4ab1ab08159",
    "4.19": "c8a1756cced134b318087b3f66239e896bb9085949d905869287bc3d9ece3029",
}
source = root / "prebuilt" / f"Image-{kernel}.gz-dtb"
assert hashlib.sha256(source.read_bytes()).hexdigest() == hashes[kernel]
shutil.copyfile(source, root / "prebuilt/Image.gz-dtb")
# Only the selected kernel belongs in the materialized tree.
for candidate in (root / "prebuilt").glob("Image-*.gz-dtb"):
    candidate.unlink()
if kernel == "4.9":
    board = root / "BoardConfig.mk"
    board.write_text(board.read_text().replace("BOARD_RAMDISK_USE_LZ4 := false", "BOARD_RAMDISK_USE_LZ4 := true"), encoding="utf8", newline="\n")
    fstab = root / "recovery/root/system/etc/recovery.fstab"
    fstab.write_text(fstab.read_text().replace("fileencryption=aes-256-xts:aes-256-cts:v2,fsverity,quota", "fileencryption=ice:aes-256-cts,quota,reservedsize=512M"), encoding="utf8", newline="\n")
# Both kernels are sourced from the OP6 series SDM845 family; physical test required.
# Hardware DTBO remains supplied by the device; do not flash DTBO.
for path in root.rglob("*"):
    if not path.is_file() or path.suffix not in (".mk", ".bp", ".sh", ".prop", ".rc"):
        continue
    text = path.read_text("utf8")
    if device == "enchilada":
        text = text.replace("OnePlus6T", "OnePlus6").replace("OnePlus 6T", "OnePlus 6").replace("A6013", "A6003").replace("fajita", "enchilada")
        if path.name == "vendorsetup.sh":
            text = text.replace("OF_SCREEN_H=2340", "OF_SCREEN_H=2280")
            text = text.replace("OF_STATUS_H=80", "OF_STATUS_H=100")
        if path.name == "BoardConfig.mk":
            text = text.replace("TW_Y_OFFSET := 80", "TW_Y_OFFSET := 100").replace("TW_H_OFFSET := -80", "TW_H_OFFSET := -100")
    else:
        if path.name == "device.mk":
            text = text.replace("TARGET_SCREEN_HEIGHT := 2280", "TARGET_SCREEN_HEIGHT := 2340")
    if path.name == "vendorsetup.sh":
        if kernel == "4.19":
            text = text.replace("export OF_USE_LZ4_COMPRESSION=1", "export OF_USE_LZ4_COMPRESSION=0")
        aliases = "enchilada, OnePlus6, oneplus 6, A6000, A6003" if device == "enchilada" else "fajita, OnePlus6T, oneplus 6t, A6010, A6013"
        text = "\n".join(f'export {line.split("=")[0].split()[-1]}="{aliases}"' if line.startswith(("export TARGET_DEVICE_ALT=", "export FOX_TARGET_DEVICES=")) else line for line in text.splitlines()) + "\n"
    path.write_text(text, "utf8", newline="\n")
if device == "enchilada":
    (root / "ofox_fajita.mk").rename(root / "ofox_enchilada.mk")
