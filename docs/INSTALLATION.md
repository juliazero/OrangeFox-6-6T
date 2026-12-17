# Installation details

### Install from Android (experimental)

The same ZIP includes a one-shot Magisk / KernelSU / APatch installer entry. Select it in the root manager's local module installer. Android must be fully booted and the bootloader unlocked. The Android path installs only to the running slot when OTA is idle, or the inactive updated slot after a successful OTA awaiting reboot. It makes and verifies a full original boot backup under `/data/adb/orangefox-boot-backups/`, and does not reboot or change the selected slot. Reboot to recovery manually after a successful install.

The ZIP is a one-shot installer with no runtime scripts or system overlay. Magisk and APatch remove the installer entry immediately; KernelSU may need inert metadata until the next boot because ksud finalizes module metadata after customize.sh exits. That entry is disabled and marked for automatic removal, with no executable files. Recovery and root-manager paths use the same validated boot-image repacker. Root may be lost because recovery replaces the boot ramdisk; root add-ons are copied to `Fox/FoxFiles` before writing boot. Kernel-patched root is not guaranteed to remain functional. Unsupported boot layouts, unavailable OTA status, inconsistent slot selection, and updates still in progress cause a safe refusal. After installing an OTA from Android, install the ZIP before rebooting; the updated slot is the only target. No addon.d hook or background OTA module is installed. Do not start an OTA while the installer is running. Both ZIP installation paths use a concise progress log. Detailed boot-image output is retained in the Android installer log under /data/adb or the recovery temporary log (also copied to Fox/logs/boot-install.log when internal storage is available).

APatch installation was tested on a physical OnePlus 6T, including the updated-slot path through its backend and a successful running-slot installation through its app. Magisk 31.1 callback handling was tested offline against its bundled installer; KernelSU callback handling was tested with simulated metadata publication. End-to-end Magisk and KernelSU installations still require hardware validation. No universal root-preservation or ROM compatibility claim is made.

### Kernel compatibility

The installer preserves the kernel, appended DTB and other boot components from the target slot. It does not match the installed kernel against the bundled prebuilt kernels or a whitelist of hashes. It reads the target kernel's embedded IKCONFIG and selects fast LZMA (1 MiB dictionary) whenever support is confirmed or the target already uses LZMA. Larger dictionary or stronger LZMA is tried only if the previous output exceeds the size limit (or the fast helper is unavailable). Otherwise gzip is preferred when supported, with the original codec retained as a compatible fallback if necessary. Absent or ambiguous IKCONFIG does not authorize an unverified new format. No trial compression or sampling is performed before the first full encode. Current recovery is captured as raw CPIO without an intermediate compression/decompression cycle. The final compressed ramdisk is independently decoded and compared byte-for-byte before repacking. The bundled static ARM64 fast encoder uses the AOSP 7-Zip SDK and is identical in both IMG files and the ZIP. The final image is verified before the selected slot is written. A conservative 48 MiB working-image limit applies to page-aligned boot components, excluding partition padding and AVB trailers; the 64 MiB partition capacity is checked separately. This is a precaution, not a measured universal bootloader maximum.

Recovery-as-boot ramdisks without first-stage files are recognized by init, a recovery binary and recovery fstab or TWRP flags, independently of Android version and previous installer metadata. Explicit retrofit layouts without first-stage files and incomplete first-stage layouts are still rejected. The layout record is retained for compatibility with older installers, not required for recognition. These checks do not imply that every custom kernel implements all recovery hardware and encryption features.

### Shared installation policy

Every installation targets exactly one boot slot, without a key selector or delay. Ordinary recovery ZIP and GUI ramdisk installations target the booted slot. Automatic recovery reinstall after a successful ROM installation targets only the opposite slot, provided its boot image was verified as changed; it never writes the booted slot, even if both changed. Android root-manager installations target the booted slot when update_engine is idle, or the inactive updated slot after a successful OTA awaiting reboot. The Android plan is verified again immediately before writing, and persistent backups are required. No installer changes the selected boot slot. Direct raw partition flashing and explicit kernel replacement are separate operations.

### Userdata compatibility

FBE V1 and V2 are detected from the on-disk fscrypt policy, rather than the Android version. The recovery also compares the installed ROM's fstab and checks ext4 compatibility. An incompatible filesystem or FBE policy is not automatically modified. A/B OTA installation warns about security patch downgrades and audits the new slot's actual FBE configuration before the automatic OTA reboot. Back up important data; a cross-policy migration may require an explicit clean installation.

## Retrofit Super backups

On a supported retrofit dynamic layout, recovery independently discovers **Super (slot A)** and **Super (slot B)**. A group is available only if its logical partition metadata and physical backing devices are valid. Each includes the complete physical system, vendor and odm images, including logical partition metadata (3984 MiB per slot on the tested 6T). Select one or both groups without switching slots. There is no separate Super format or raw Super flash option.

Restore one Super group at a time to its original slot, while the retrofit layout is still recognized. All three raw images must have matching SHA-256 sidecars. Recovery verifies them before obtaining exclusive access to all three physical devices and verifies each image again after writing. Restoring an inactive slot leaves the active slot's mappings intact. Reboot recovery before any further recovery operation. An interrupted or failed write is not atomic; retry from recovery before booting Android.

For automation:

```sh
adb shell twrp backup U        # Booted slot
adb shell twrp backup V        # Other slot
adb shell twrp backup UV       # Both slots
adb shell twrp restore /path/to/backup U  # Booted slot
adb shell twrp restore /path/to/backup V  # Other slot
```

Backup names use the installed ROM's verified identity, e.g. `2026-12-04--17-24-15_Evolution_X_12.3`. If a reliable release version is unavailable, the name omits the version rather than using a generic build ID.

## Fastbootd

On a recognized dynamic layout, reboot to fastbootd and use `fastboot getvar is-userspace` to distinguish it from bootloader fastboot. Both use USB identity `18D1:D00D` on this project. V75 passed real flash and complete SHA-256 readback of `vendor_b`, `boot_b`, `dtbo_b`, `vbmeta_b`, `abl_b`, `tz_b`, `xbl_b` and `xbl_config_b` using their original contents on the physical 6T. This is not a bootloader downgrade test. Avoid writing raw physical backing partitions as though they were logical partitions.
