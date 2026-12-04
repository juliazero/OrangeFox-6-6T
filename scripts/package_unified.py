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

def patch_installer(text, slot_code):
    text = re.sub(r'^TARGET_DEVICE=.*$', 'TARGET_DEVICE="OP6xT"', text, count=1, flags=re.M)
    text = re.sub(r'^TARGET_DEVICE_ALT=.*$', 'TARGET_DEVICE_ALT="enchilada, fajita, OnePlus6, OnePlus6T, A6000, A6003, A6010, A6013"', text, count=1, flags=re.M)
    for var, value in (("FOX_VANILLA_BUILD", "1"), ("FOX_INSTALLER_DISABLE_AUTOREBOOT", "1")):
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
    old_unpack = '"$tool" unpack recovery.img || abort'
    if text.count(old_unpack) != 1:
        raise ValueError("Unexpected upstream ramdisk unpack")
    text = text.replace(old_unpack, '"$tool" unpack -n recovery.img || abort', 1)
    start = text.index("# deal with both slots", text.index("# deal with ramdisk cpio"))
    end = text.index("# tidy up", start)
    if "repack boot.img" not in text[start:end]:
        raise ValueError("Unexpected upstream AB installer")
    return text[:start] + slot_code + "\n\n" + text[end:]

def package(source, kernels, output, root_assets=None):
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
                               pathlib.Path(__file__).with_name("unified-install-slots.sh").read_text())
        archive = output/"OrangeFox-OP6xT.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for info in original.infolist():
                name = info.filename
                if name in addons or name in ("META-INF/MANIFEST.MF", "META-INF/CERT.SF", "META-INF/CERT.RSA"):
                    continue
                data = original.read(name)
                if name == INSTALLER:
                    data = text.encode()
                elif name == "recovery.img":
                    data = images["4.9"]
                if name != "op6xt-repack.sh":
                    z.writestr(info, data)
            z.writestr("op6xt-repack.sh", pathlib.Path(__file__).with_name("unified-repack.sh").read_bytes())
            # Keep root installers outside the boot ramdisk; copy signed APK bytes unchanged.
            for name, path in addons.items():
                z.write(path, name, compress_type=zipfile.ZIP_STORED)
        for version, image in images.items():
            (output/f"OrangeFox-OP6xT-{version}.img").write_bytes(image)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert split_image(z.read("recovery.img"))[2] == ramdisk
        for name, path in addons.items():
            assert z.namelist().count(name) == 1
            assert hashlib.sha256(z.read(name)).digest() == hashlib.sha256(path.read_bytes()).digest()
    (output/"SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(output.iterdir()) if p.suffix in (".img", ".zip")))
    print("Both IMG files use exactly the same ramdisk; unified ZIP preserves ROM kernels.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("source", "kernels", "output"):
        parser.add_argument(arg, type=pathlib.Path)
    parser.add_argument("--root-assets", type=pathlib.Path)
    args = parser.parse_args()
    package(args.source, args.kernels, args.output, args.root_assets)
