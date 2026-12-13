"""Create two v1 boot images from one compiled recovery and one installer."""
import argparse
import hashlib
import lzma
import subprocess
import zlib
import pathlib
import re
import struct
import zipfile
import root_addons

PAGE = 4096
MAX_BOOT = 64 * 1024 * 1024
INSTALLER = "META-INF/com/google/android/update-binary"
from release_version import Release, AUTHOR, BASE_VERSION

def pad(data):
    return data + bytes((-len(data)) % PAGE)

def boot_id(kernel, ramdisk):
    h = hashlib.sha1()
    for part in (kernel, ramdisk, b"", b""):
        h.update(part)
        h.update(struct.pack("<I", len(part)))
    return h.digest()

def split_image(image):
    if image[:8] != b"ANDROID!" or len(image) < PAGE:
        raise ValueError("Not an Android boot image")
    ks, _, rs, _, ss, _, _, page, version = struct.unpack_from("<9I", image, 8)
    dtbo_size, dtbo_offset, header_size = struct.unpack_from("<IQI", image, 1632)
    if (page, version, ss, dtbo_size, dtbo_offset, header_size) != (PAGE, 1, 0, 0, 0, 1648):
        raise ValueError("Unsupported boot layout")
    start = PAGE + ((ks + PAGE - 1) // PAGE) * PAGE
    end = start + rs
    if not ks or not rs or end > len(image) or any(image[end:]):
        raise ValueError("Invalid components or nonzero trailing data")
    kernel, ramdisk = image[PAGE:PAGE+ks], image[start:end]
    if image[576:596] != boot_id(kernel, ramdisk):
        raise ValueError("Invalid original boot ID")
    return image[:PAGE], kernel, ramdisk

def make_image(header, kernel, ramdisk):
    header = bytearray(header)
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 16, len(ramdisk))
    header[576:608] = boot_id(kernel, ramdisk) + bytes(12)
    out = bytes(header) + pad(kernel) + pad(ramdisk)
    if len(out) > MAX_BOOT:
        raise ValueError("Recovery exceeds the 64 MiB boot partition")
    assert split_image(out)[1:] == (kernel, ramdisk)
    return out

def ramdisk_lzma(ramdisk):
    # The Android build emits legacy LZ4. Recompress losslessly, without
    # changing any CPIO entries, using the format tested on SDM845.
    if ramdisk.startswith(b"\x02\x21\x4c\x18"):
        raw = subprocess.run(["lz4", "-d", "-c", "-"], input=ramdisk,
                             stdout=subprocess.PIPE, check=True).stdout
    elif ramdisk.startswith(b"\x1f\x8b"):
        raw = zlib.decompress(ramdisk, 31)
    else:
        raw = lzma.decompress(ramdisk, format=lzma.FORMAT_ALONE)
    if not raw.startswith((b"070701", b"070702")):
        raise ValueError("Ramdisk is not a newc CPIO archive")
    result = lzma.compress(raw, format=lzma.FORMAT_ALONE, preset=5)
    if lzma.decompress(result, format=lzma.FORMAT_ALONE) != raw:
        raise ValueError("LZMA ramdisk round-trip failed")
    print(f"Ramdisk: {len(ramdisk)} -> {len(result)} bytes")
    return result

def require_lzma_kernel(kernel):
    raw = zlib.decompressobj(31).decompress(kernel)
    start = raw.find(b"IKCFG_ST")
    end = raw.find(b"IKCFG_ED", start + 8)
    if start < 0 or end < 0:
        raise ValueError("Kernel config unavailable")
    config = zlib.decompress(raw[start+8:end], 31)
    if b"CONFIG_RD_LZMA=y" not in config.splitlines():
        raise ValueError("Kernel lacks LZMA initramfs support")



def root_dispatch():
    return pathlib.Path(__file__).with_name("unified-root-dispatch.sh").read_text()

def root_installer_entries(release):
    here = pathlib.Path(__file__).parent
    customize = (here / "unified-root-customize.sh").read_text()
    if not customize.startswith("SKIPUNZIP=1\n"):
        raise ValueError("Missing SKIPUNZIP marker")
    return {
        "op6xt-repack.sh": (here / "unified-repack.sh").read_bytes(),
        "op6xt-android-install.sh": (here / "unified-android-install.sh").read_bytes(),
        "op6xt-android-guard.sh": (here / "unified-android-guard.sh").read_bytes(),
        "customize.sh": customize.replace("SKIPUNZIP=1\n", "SKIPUNZIP=1\n"+root_dispatch()+"\n", 1).encode(),
        "module.prop": (
            "id=orangefox_op6xt_installer\n"
            f"name={release.manager_name}\n"
            f"version={release.version}\nversionCode={release.version_code}\nauthor={release.manager_author}\n"
            f"description=Based on OrangeFox {BASE_VERSION}; one-shot recovery installer. No runtime modifications; temporary KernelSU entry is removed on reboot.\n"
        ).encode(),
    }

def patch_installer(text, slot_code, release):
    text = re.sub(r'^TARGET_DEVICE=.*$', 'TARGET_DEVICE="OP6xT"', text, count=1, flags=re.M)
    text = re.sub(r'^TARGET_DEVICE_ALT=.*$', 'TARGET_DEVICE_ALT="enchilada, fajita, OnePlus6, OnePlus6T, A6000, A6003, A6010, A6013"', text, count=1, flags=re.M)
    for var, value in (("FOX_VANILLA_BUILD", "1"), ("FOX_INSTALLER_DISABLE_AUTOREBOOT", "1"), ("FOX_RESET_SETTINGS", "disabled")):
        text, count = re.subn(r'^'+var+r'=.*$', var+'="'+value+'"', text, flags=re.M)
        if count != 1:
            raise ValueError("Missing installer flag "+var)
    old = "CheckRequirements() {"
    guard = """CheckRequirements() {
   case "$($GETPROP ro.boot.project_name):$($GETPROP ro.boot.project_codename)" in
     17819:|17819:enchilada|:enchilada|18801:|18801:fajita|:fajita) ;;
     *) abort "Unsupported or conflicting OnePlus project identity" ;;
   esac
   [ "$BOOTMODE" = "false" ] || abort "Install from recovery, not Android."
   [ ! -e "$RECOVERY_PARTITION"_b ] || abort "Unexpected dedicated recovery partition."
"""
    if text.count(old) != 1:
        raise ValueError("Unsupported CheckRequirements")
    text = text.replace(old, guard, 1)
    start = text.index("AB_Install_Recovery() {")
    end = text.index("# install the recovery\nInstall_Recovery() {", start)
    if "repack boot.img" not in text[start:end] or "ramdisk-ofrp.cpio" not in text[start:end]:
        raise ValueError("Unexpected upstream AB installer")
    text = preserve_storage_mounts(text[:start] + slot_code + "\n\n" + text[end:])
    # Quiet ZIP extraction; preserve the exit code and stderr.
    extraction = '   unzip -o "$ZIPFILE"\n'
    if text.count(extraction) != 1:
        raise ValueError("Unexpected ZIP extraction command")
    text = text.replace(extraction, '   unzip -oq "$ZIPFILE" || abort "ZIP extraction failed."\n', 1)
    # Normalize shared file modes after recovery-side extraction.
    text = normalize_addon_permissions(text)
    # Copy the low-level repack log separately from the normal recovery log.
    log_copy = 'cp -a /tmp/recovery.log $internal_SD/Fox/logs/install.log'
    if text.count(log_copy) != 1:
        raise ValueError("Unexpected recovery log backup")
    text = text.replace(log_copy, r'''cp -a /tmp/recovery.log "$internal_SD/Fox/logs/install.log"
        if [ -n "$OP6XT_INSTALL_LOG" ]; then
            cp "$OP6XT_INSTALL_LOG" "$internal_SD/Fox/logs/boot-install.log"
        fi
        for fox_log in install.log boot-install.log; do
            fox_log_path="$internal_SD/Fox/logs/$fox_log"
            [ -f "$fox_log_path" ] && [ ! -L "$fox_log_path" ] || continue
            chown media_rw:media_rw "$fox_log_path" && chmod 0664 "$fox_log_path" ||
                ui_print "! Could not set shared log permissions: $fox_log"
        done''', 1)
    # The ROM updater already selects the next boot slot. Never instruct
    # users to switch it manually after installing OrangeFox.
    slot_hint = (
        r'(?m)^[ \t]*if \[ "\$FOX_VIRTUAL_AB_DEVICE" != "1" \]; then[ \t]*\n'
        r'[ \t]*ui_print "- If you have just flashed a ROM, first switch the slot before rebooting OrangeFox\."[ \t]*\n'
        r'(?:[ \t]*ui_print " "[ \t]*\n)*'
        r'[ \t]*fi[ \t]*\n'
    )
    text, count = re.subn(slot_hint, "", text)
    if count != 1:
        raise ValueError("Unexpected upstream manual slot-switch hint")
    old_banner = (
        '\tui_print "*************************************"\n'
        '\tui_print "*** |OrangeFox Recovery Project|  ***"\n'
        '\tui_print "***   |By The OrangeFox Team|     ***"\n'
        '\tui_print "***   |Installer V:$MOD_DATE|      ***"\n'
        '\tui_print "*************************************"'
    )
    if text.count(old_banner) != 1:
        raise ValueError("Unexpected upstream installer banner")
    text = text.replace(old_banner, "\n".join(f'\tui_print "{line}"' for line in release.banner), 1)
    text = text.replace("OrangeFox (R12.0) for ", f"OrangeFox OP6xT {release.version} ({BASE_VERSION}) for ")
    # Magisk's direct ZIP path runs update-binary. KernelSU/APatch invoke
    # their own module backend and source customize.sh instead.
    if not text.startswith("#!/system/bin/sh\n"):
        raise ValueError("Unexpected installer interpreter")
    dispatch = root_dispatch()
    entry = (
        'if [ "$(getprop sys.boot_completed)" = 1 ] && [ "$(getprop ro.bootmode)" != recovery ]; then\n'
        + "".join(f'    echo "{line}"\n' for line in release.banner)
        + '    op6xt_android_dispatch "$3"\n    exit $?\nfi\n'
    )
    return text.replace("#!/system/bin/sh\n", "#!/system/bin/sh\n"+dispatch+"\n"+entry, 1)

def normalize_addon_permissions(text):
    owner = 'chown -R "media_rw:media_rw" "$internal_SD/Fox"'
    if text.count(owner) != 1:
        raise ValueError("Unexpected upstream FoxFiles ownership setup")
    return text.replace(owner, owner + r'''
        # Do not change settings, backups or private installer staging files.
        for fox_addon in Magisk.zip uninstall.zip APatch.zip APatch-uninstall.zip; do
            fox_addon_path="$internal_SD/Fox/FoxFiles/$fox_addon"
            [ -f "$fox_addon_path" ] && [ ! -L "$fox_addon_path" ] ||
                abort "Missing or invalid root add-on: $fox_addon"
            chmod 0664 "$fox_addon_path" || abort "Cannot set add-on permissions: $fox_addon"
        done''', 1)

def preserve_storage_mounts(text):
    # Snapshot before installer mount helpers can change the recovery session.
    old = "Main() {"
    assert text.count(old) == 1, "Unsupported installer entry point"
    text = text.replace(old, """Main() {
    # Preserve mounts owned by the recovery session.
    OP6XT_DATA_WAS_MOUNTED=$(is_mounted /data)
    OP6XT_SDCARD_WAS_MOUNTED=$(is_mounted /sdcard)""", 1)
    old = '   umount_part "/data"'
    assert text.count(old) == 1, "Unsupported /data cleanup"
    text = text.replace(old, '   [ "$OP6XT_DATA_WAS_MOUNTED" = "1" ] || umount_part "/data"', 1)
    old = '[ "$internal_SD" = "/sdcard" ] && umount_part "$internal_SD"'
    assert text.count(old) == 1, "Unsupported /sdcard cleanup"
    text = text.replace(old, '[ "$internal_SD" = "/sdcard" ] && [ "$OP6XT_SDCARD_WAS_MOUNTED" != "1" ] && umount_part "$internal_SD"', 1)
    return text

def package(source, kernels, output, root_assets=None, release=Release()):
    subprocess.run(["bash", str(pathlib.Path(__file__).with_name("test_unified_helpers.sh"))], check=True)
    output.mkdir(parents=True, exist_ok=True)
    archives = sorted(p for p in source.glob("OrangeFox*.zip") if not p.stem.endswith("_lite"))
    if len(archives) != 1:
        raise ValueError(f"Expected one built OrangeFox installer, got {archives}")
    addons = root_addons.entries(root_addons.stage(root_assets or source / '.root-addons'))
    with zipfile.ZipFile(archives[0]) as original:
        header, base_kernel, ramdisk = split_image(original.read("recovery.img"))
        if base_kernel != (kernels/"Image-4.9.gz-dtb").read_bytes():
            raise ValueError("Built image does not contain expected 4.9 prebuilt")
        ramdisk = ramdisk_lzma(ramdisk)
        images = {}
        for version in ("4.9", "4.19"):
            k = (kernels/f"Image-{version}.gz-dtb").read_bytes()
            require_lzma_kernel(k)
            images[version] = make_image(header, k, ramdisk)
        # Do not publish a legacy runtime whose post-install copies are stale.
        import os
        if os.environ.get("ORANGEFOX_LEGACY_RUNTIME") == "1":
            from verify_legacy_runtime import verify
            verify(images["4.9"])
            verify(images["4.19"])
        text = patch_installer(original.read(INSTALLER).decode(),
                               pathlib.Path(__file__).with_name("unified-install-slots.sh").read_text(), release)
        installer_entries = root_installer_entries(release)
        from verify_legacy_runtime import entries
        mode, codec = entries(lzma.decompress(ramdisk, format=lzma.FORMAT_ALONE))["system/bin/op6xt-fast-lzma"]
        if not mode & 0o111:
            raise ValueError("Fast LZMA compressor is not executable")
        installer_entries["op6xt-fast-lzma"] = codec
        archive = output / release.zip_name
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for info in original.infolist():
                name = info.filename
                if name in addons or name in installer_entries or name in ("META-INF/MANIFEST.MF", "META-INF/CERT.SF", "META-INF/CERT.RSA"):
                    continue
                data = original.read(name)
                if name == INSTALLER:
                    data = text.encode()
                elif name == "recovery.img":
                    data = images["4.9"]
                z.writestr(info, data)
            for name, data in installer_entries.items():
                z.writestr(name, data)
            # Keep root installers outside the boot ramdisk; copy signed APK bytes unchanged.
            for name, path in addons.items():
                info = zipfile.ZipInfo.from_file(path, name)
                info.create_system = 3
                info.external_attr = (0o100664 << 16)
                info.compress_type = zipfile.ZIP_STORED
                z.writestr(info, path.read_bytes())
        for version, image in images.items():
            (output / release.image_name(version)).write_bytes(image)
    with zipfile.ZipFile(archive) as z:
        from verify_legacy_runtime import verify_shared_installer
        verify_shared_installer(images, z, release)
        assert z.testzip() is None
        assert split_image(z.read("recovery.img"))[2] == ramdisk
        assert len(z.namelist()) == len(set(z.namelist()))
        assert z.read("META-INF/com/google/android/updater-script").strip() == b"#MAGISK"
        for name in (INSTALLER, "customize.sh", "op6xt-repack.sh", "op6xt-android-install.sh", "op6xt-android-guard.sh"):
            subprocess.run(["bash", "-n"], input=z.read(name), check=True)
        for name, data in installer_entries.items():
            assert z.read(name) == data
        for name, path in addons.items():
            assert z.namelist().count(name) == 1
            assert hashlib.sha256(z.read(name)).digest() == hashlib.sha256(path.read_bytes()).digest()
    (output/"SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(output / name for name in release.assets)))
    print("Both IMG files use exactly the same ramdisk; unified ZIP preserves ROM kernels.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("source", "kernels", "output"):
        parser.add_argument(arg, type=pathlib.Path)
    parser.add_argument("--root-assets", type=pathlib.Path)
    parser.add_argument("--version", default=Release().version)
    args = parser.parse_args()
    package(args.source, args.kernels, args.output, args.root_assets, Release(args.version))
