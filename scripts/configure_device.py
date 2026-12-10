"""Materialize a device-specific recovery tree from the shared OP6 series tree."""
import pathlib
import sys
import shutil
import hashlib
import os
unified = os.environ.get("ORANGEFOX_UNIFIED") == "1"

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
if kernel == "4.9" and not unified:
    fstab = root / "recovery/root/system/etc/recovery.fstab"
    fstab.write_text(fstab.read_text().replace("fileencryption=aes-256-xts:aes-256-cts:v2,fsverity,quota", "fileencryption=ice:aes-256-cts,quota,reservedsize=512M"), encoding="utf8", newline="\n")
# Both kernels are sourced from the OP6 series SDM845 family; physical test required.
# Hardware DTBO remains supplied by the device; do not flash DTBO.
for path in root.rglob("*"):
    if not path.is_file() or path.suffix not in (".mk", ".bp", ".sh", ".prop", ".rc"):
        continue
    text = path.read_text("utf8")
    # Resolve the shared template to the original fajita baseline before
    # applying the existing device-specific configuration below.
    if path.name == "AndroidProducts.mk":
        text = text.replace("ofox_op6xt.mk", "ofox_fajita.mk")
    elif path.name == "Android.mk":
        text = text.replace("ifeq ($(TARGET_DEVICE), op6xt)", "ifeq ($(TARGET_DEVICE), fajita)")
    elif path.name in ("BoardConfig.mk", "device.mk"):
        text = text.replace("device/oneplus/op6xt", "device/oneplus/fajita")
    elif path.name == "ofox_op6xt.mk":
        text = text.replace("op6xt", "fajita").replace("OnePlus OP6xT", "OnePlus A6013").replace("OP6xT", "OnePlus6T")
    elif path.name == "vendorsetup.sh":
        text = text.replace('FOX_BUILD_DEVICE="op6xt"', 'FOX_BUILD_DEVICE="fajita"')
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
        if unified:
            aliases = "enchilada, fajita, OnePlus6, OnePlus6T, A6000, A6003, A6010, A6013, OP6xT"
            text = text.replace("export FOX_VANILLA_BUILD=1", "export FOX_VANILLA_BUILD=0\nexport OF_DONT_PATCH_ON_FRESH_INSTALLATION=1")
            text = text.replace("OF_SUPPORT_ALL_BLOCK_OTA_UPDATES=0", "OF_SUPPORT_ALL_BLOCK_OTA_UPDATES=1")
            text = text.replace("OF_PATCH_AVB20=1", "OF_PATCH_AVB20=0")
        text = "\n".join(f'export {line.split("=")[0].split()[-1]}="{aliases}"' if line.startswith(("export TARGET_DEVICE_ALT=", "export FOX_TARGET_DEVICES=")) else line for line in text.splitlines()) + "\n"
    path.write_text(text, "utf8", newline="\n")
(root / "ofox_op6xt.mk").rename(root / f"ofox_{device}.mk")

if unified:
    scripts = pathlib.Path(__file__).parent
    for source_name, target_name in [("unified-runatboot.sh", "runatboot.sh"), ("unified-fstab.sh", "op6xt-fstab.sh"), ("unified-repack.sh", "op6xt-repack.sh"), ("unified-ota-fbe-check.sh", "op6xt-ota-fbe-check.sh"), ("unified-fbe-common.sh", "op6xt-fbe-common.sh")]:
        target = root / "recovery/root/system/bin" / target_name
        shutil.copyfile(scripts / source_name, target)
        target.chmod(0o755)

    # Unified update_engine uses a manifest-driven backing file helper.
    target = root / "recovery/root/system/bin/op6xt-ota-fakepartitions.sh"
    shutil.copyfile(scripts / "legacy-pie/runtime/ota-fakepartitions.sh", target)
    target.chmod(0o755)
    # Unified OTA handles absent partitions on demand. The old service
    # loops forever and must never create backing files during recovery boot.
    p = root / "recovery/root/system/bin/patchfakepartitions-service.sh"
    p.write_text("#!/system/bin/sh\n# Legacy boot-time fake partitions disabled.\nexit 0\n", newline="\n")

    # Select exactly one declared Keymaster HAL before hwservicemanager starts.
    # Both variants are immutable templates; never declare an unstarted HAL.
    manifest = root / "recovery/root/vendor/etc/vintf/manifest.xml"
    source = manifest.read_bytes()
    start = source.index(b"<name>android.hardware.keymaster</name>")
    end = source.index(b"</hal>", start)
    km4 = source[start:end]
    assert km4.count(b"4.0") == 2
    for version, data in [("3", source[:start] + km4.replace(b"4.0", b"3.0") + source[end:]), ("4", source)]:
        (manifest.parent.parent / ("op6xt-manifest-km" + version + ".xml")).write_bytes(data)

    # OP6xT single configfs owner: the recovery core init handles USB functions.
    # Device rc only declares configfs and the hardware-supplied controller.
    p = root / "recovery/root/init.recovery.usb.rc"
    p.write_text("""# OP6xT: USB gadget is owned by recovery init.rc.
on init
    setprop sys.usb.configfs 1

on property:ro.boot.usbcontroller=*
    setprop sys.usb.controller ${ro.boot.usbcontroller}
""", encoding="utf-8", newline="\n")
    p = root / "recovery/root/init.recovery.qcom.rc"
    s = p.read_text()
    # Do not force USB OTG host role during peripheral gadget startup.
    lines = s.splitlines(keepends=True)
    assert sum("/power_supply/usb/otg_switch 1" in line for line in lines) == 1
    assert sum(line.strip() == "start patchfakepartitions-service" for line in lines) == 1
    p.write_text("".join(line for line in lines if "/power_supply/usb/otg_switch 1" not in line and line.strip() != "start patchfakepartitions-service"), encoding="utf-8", newline="\n")
    with p.open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n# Select the RAM-backed VINTF manifest before on init.\n"
                "on early-init && property:ro.boot.project_name=17819\n"
                "    copy /vendor/etc/op6xt-manifest-km3.xml /vendor/etc/vintf/manifest.xml\n"
                "on early-init && property:ro.boot.project_codename=enchilada\n"
                "    copy /vendor/etc/op6xt-manifest-km3.xml /vendor/etc/vintf/manifest.xml\n")
