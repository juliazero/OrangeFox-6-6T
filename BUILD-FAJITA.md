# Experimental unified OrangeFox OP6xT (OnePlus 6/6T)

Fork base: Wishmasterflo/ofox_fajita android-12.1, commit be79f86aeec30f2f2c2fb7e02384920990589d49.

## Build and installation targets
CI builds the recovery once, using the existing internal fajita product and 4.9 kernel.
The packaging script emits two boot header v1 IMG files with identical ramdisk bytes
and the selected 4.9 / 4.19 kernel+DTB, validates boot IDs and the 64 MiB limit, and
creates one unsigned experimental OrangeFox-OP6xT.zip. The ZIP preflights both boot
slots, retains each ROM's kernel and DTB (apart from the upstream initramfs marker
reversal), repacks the ramdisk, checks partition size, writes inactive then active,
and verifies readback. This is not an atomic two-slot update; keep boot backups.
The ZIP must be installed from recovery with signature verification disabled.
No release is published automatically. No DTBO, userdata or super layout conversion
is performed by the installer. Do not cross-flash ROMs intended for a different model.

Kernel sources:
- 4.9.337: upstream V7 kernel+DTB.
- 4.19.325-cip136-st20-perf-g2f73795de38e: verified original LineageOS 24 boot kernel+DTB.
  Source: https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff
- Hashes: kernels.sha256.

## Compatibility work
Hardware identity is selected using bootloader project name/codename (17819 or
18801). Recovery geometry and per-device OTA aliases are set at runtime.
The active ROM vendor fstab is inspected using a read-only mount to select
userdata filesystem and encryption settings. If unavailable, known kernel-era
FBE defaults are a fallback, not proof of correct decryption.
liblp metadata is checked for conventional and retrofit dynamic layouts before
selecting logical mounts. Raw system/vendor image operations are hidden on
dynamic layouts; raw super operations are not offered on retrofit layouts.
Ambiguous metadata or unavailable required logical mappings stops recovery startup.

Both legacy block OTA and payload OTA flags are enabled in the unified recovery.
This requires non-vanilla recovery configuration because upstream forbids the
block OTA flag with vanilla. Fresh-installation patching and automatic AVB
patching are disabled; the ZIP itself uses the upstream vanilla installer behavior.

OxygenOS 8-11, official and unofficial LineageOS versions, legacy and retrofit
layouts are compatibility targets, NOT verified support. Old firmware/keymaster,
new encryption formats, OTA signatures, block OTA preconditions, kernel/DTBO
compatibility on enchilada and real OTA installs all need physical tests.
Do not install on important data or release publicly before validation.
Review licensing and corresponding kernel source availability before distributing.

## CI efficiency
One source sync and one full build; shared 4 GB compiler cache under the writable
Android source root. Optional clang-tidy is disabled by default (manual dispatch
can retain it); resource diagnostics every minute. First failure stops packaging.
Local unified build (fresh Linux source tree):
```sh
export ORANGEFOX_UNIFIED=1
bash build-local.sh /absolute/path/fox_12.1 fajita 4.9
python3 scripts/package_unified.py build-output/fajita/4.9 prebuilt build-output/OP6xT
```
The legacy generator remains available on an unpatched source tree without
ORANGEFOX_UNIFIED.
