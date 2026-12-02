"""Materialize a device-specific recovery tree from the shared OP6 series tree."""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
device = sys.argv[2]
assert device in ("fajita", "enchilada")
# The shared kernel comes from LineageOS 24 for the SDM845 family.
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
        aliases = "enchilada, OnePlus6, oneplus 6, A6000, A6003" if device == "enchilada" else "fajita, OnePlus6T, oneplus 6t, A6010, A6013"
        text = "\n".join(f'export {line.split("=")[0].split()[-1]}="{aliases}"' if line.startswith(("export TARGET_DEVICE_ALT=", "export FOX_TARGET_DEVICES=")) else line for line in text.splitlines()) + "\n"
    path.write_text(text, "utf8", newline="\n")
if device == "enchilada":
    (root / "ofox_fajita.mk").rename(root / "ofox_enchilada.mk")
