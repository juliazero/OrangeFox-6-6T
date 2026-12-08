# OrangeFox Recovery for OnePlus 6 and 6T

Unified OrangeFox R12.0 recovery based on the Android 12.1 recovery source tree. One installer supports both **OnePlus 6 (enchilada)** and **OnePlus 6T (fajita)**, with separate temporary-boot images for the two kernel generations.

This is an unofficial build, based on [Wishmasterflo/ofox_fajita](https://github.com/Wishmasterflo/ofox_fajita). Physical testing is currently limited to the OnePlus 6T.

## Features

- Native A/B and retrofit dynamic partition support, including full payload OTA installation and automatic recovery reinstallation on the updated slot.
- Runtime device, ROM, storage layout and encryption detection; no separate device-specific ZIPs.
- File-based encryption with validated OxygenOS 9/10/11 compatibility profiles and upstream decryption for newer Android ROMs.
- Automatic PIN/password detection and support for 3×3 through 6×6 unlock patterns where supported by the installed ROM.
- CPU-only ARM64 NEON rendering and asynchronous DRM presentation, targeting 60 FPS. Time-based kinetic scrolling; synchronous 30 FPS scanout on stock OxygenOS 9; fallback when asynchronous commits are unavailable.
- Backup and restore checks, MTP, and optional Magisk and APatch install/uninstall add-ons.
- Built-in diagnostic screen when required partition discovery fails; ADB and reboot controls remain available while normal install, wipe and decrypt actions are disabled.
- Complete, slot-specific retrofit Super backups with mandatory SHA-256 verification before and after restore.
- Automatic backup names use the detected ROM name and release version when available.
- Fastbootd supports retrofit dynamic partition flashing and uses the existing Android Bootloader Interface driver on Windows.
- Format Data defaults to EXT4 on recognized stock OxygenOS 9/10/11 profiles; custom ROM defaults are unchanged.

## Downloads

Obtain the build artifacts from the [GitHub Actions workflow](../../actions/workflows/build.yml) or the [Releases page](../../releases).

| File | Purpose |
| --- | --- |
| `OrangeFox-R12.0-v1.0.0-OP6xT.zip` | Unified recovery installer; also accepts Android root-manager installation on supported ROMs (experimental). Preserves ROM kernels and native first-stage ramdisks. |
| `OrangeFox-R12.0-v1.0.0-OP6xT-4.9.img` | Temporary boot on compatible legacy 4.9-kernel firmware (such as stock OxygenOS 11 on the 6T). |
| `OrangeFox-R12.0-v1.0.0-OP6xT-4.19.img` | Temporary boot on compatible 4.19-kernel ROMs. |
| `SHA256SUMS` | Verify downloaded artifacts before use. |

The kernel used for temporary boot must be compatible with the **active slot's firmware and ROM**. A 4.9 image is not interchangeable with a 4.19 image.

## Installation

Back up important data and the boot images for both slots before installing. An unlocked bootloader is required for temporary boot.

1. Choose the recovery image matching the active ROM's kernel generation.
2. Enter the bootloader and temporarily boot the image with `fastboot boot OrangeFox-R12.0-v1.0.0-OP6xT-4.19.img` (or the 4.9 image where appropriate).
3. From a compatible recovery, install `OrangeFox-R12.0-v1.0.0-OP6xT.zip` to install or update OrangeFox persistently. The generated installer ZIP is unsigned; if necessary, disable ZIP signature verification for this specific trusted, checksum-verified file.
4. Reboot to recovery and verify that it starts and can access the expected storage.

Do **not** flash the temporary-boot IMG directly to the boot partition. The installer repacks the ROM boot images instead. Installing recovery can overwrite an existing root installation; reinstall root separately if required. The installer does not format userdata, modify DTBO, or convert the partition layout. Switching between ROMs with different userdata encryption requirements may require a separate ROM-specific clean installation. Format Data deletes internal storage as well, including the optional root add-on files under Fox/FoxFiles. Reinstall the OrangeFox ZIP to restore those add-ons.

### Install from Android (experimental)

The same ZIP includes a one-shot Magisk / KernelSU / APatch installer entry. Select it in the root manager's local module installer. Android must be fully booted and the bootloader unlocked. The Android path updates **only the running slot when OTA is idle, or the new slot after a successful OTA awaiting reboot**, makes and verifies a full original boot backup under `/data/adb/orangefox-boot-backups/`, and does not reboot or change the selected slot. Reboot to recovery manually after a successful install.

The ZIP is a one-shot installer with no runtime scripts or system overlay. Magisk and APatch remove the installer entry immediately; KernelSU may need inert metadata until the next boot because ksud finalizes module metadata after customize.sh exits. That entry is disabled and marked for automatic removal, with no executable files. Recovery and root-manager paths use the same validated boot-image repacker. Root may be lost because recovery replaces the boot ramdisk; root add-ons are copied to `Fox/FoxFiles` before writing boot. Kernel-patched root is not guaranteed to remain functional. Unsupported boot layouts, unavailable OTA status, inconsistent slot selection, and updates still in progress cause a safe refusal. After installing an OTA from Android, install the ZIP before rebooting; it selects the updated slot without modifying the running slot. No addon.d hook or background OTA module is installed. Do not start an OTA while the installer is running. Both ZIP installation paths use a concise progress log. Detailed boot-image output is retained in the Android installer log under /data/adb or the recovery temporary log (also copied to Fox/logs/boot-install.log when internal storage is available).

APatch installation was tested on a physical OnePlus 6T, including the updated-slot path through its backend and a successful running-slot installation through its app. Magisk 31.1 callback handling was tested offline against its bundled installer; KernelSU callback handling was tested with simulated metadata publication. End-to-end Magisk and KernelSU installations still require hardware validation. No universal root-preservation or ROM compatibility claim is made.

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

## Compatibility and validation

The following summarizes testing on a physical OnePlus 6T. Earlier results are not automatically a guarantee for every ROM version or subsequent build.

| Configuration | Validation |
| --- | --- |
| OxygenOS 9.0.17 | V66: full OTA and automatic recovery reinstallation. V68: native 4.9.106 boot, DE and CE decryption (no credential and PIN), MTP and Format Data with active legacy crypto services. Earlier candidates also passed pattern, password and backup/restore. V73: clean EXT4 format, FBE and successful migration to OxygenOS 11 without formatting. |
| OxygenOS 10.3.12 | FBE, MTP and backup/restore passed on earlier candidates with the stock 4.9.179 kernel. Not fully retested on V75. |
| OxygenOS 11.1.2.2 | Password, PIN, pattern, MTP, backup/restore and full OTA passed on earlier candidates, including the stock 4.9.227 kernel. V73: successful upgrade from OxygenOS 9 on EXT4, recovery boot and decryption with the original password. |
| LineageOS 22.2 / Android 15 (official, 2026-12-01) | V106: native 4.9 boot, FBE V1 probe and PIN decryption, ADB/MTP, explicit Format Data on incompatible ext4. V107: unified ZIP installation on both slots with intact data mounts and root add-ons. Earlier builds passed full OTA. |
| LineageOS 23.2 / Android 16 (unofficial, 2026-02-22) | V104: clean FBE V2 install, native 4.19 recovery, DE/CE decryption, ADB/MTP; OTA to LOS 24 with the original PIN and verified test-file digest. |
| LineageOS 24.0 / Android 17 (unofficial, 2026-11-16) | V104: FBE V2 and OTA from LOS 23.2 with preserved data. V78: 4.19.325 temporary boot, PIN decryption, ZIP reinstallation, preserved internal storage mounts, Android boot and installed recovery boot with PIN decryption. Compact LZMA ramdisk for the verified kernel/DTB combination; offline clean-image installation and reinstallation passed. |
| crDroid 11.12 / Android 15 (2025-12-24) | V65/V66: SquashFS vendor support, native recovery boot, ROM detection and FBE with kernel 4.9, including KernelSU Next. Full OTA tested during development. V75: fastbootd logical vendor flash, physical and critical firmware flash, SHA-256 readback and recovery reboot verified. Earlier FBE results require a ROM-compatible userdata installation. |
| DerpFest 17 / Android 17 | V63/V64: static A/B OTA, native recovery boot, ROM detection and FBE with pattern. |
| Evolution X 17 / Android 17 (12.3, 2026-10-29) | V59: FBE, 6×6 pattern, full A→B OTA, automatic recovery reinstallation, Android boot and installed recovery boot. V63: ROM release detection, both-slot Super backup and inactive restore. V62: active restore and invalid-backup rejection. |
| OnePlus 6 (enchilada) | Device detection and packaging support; no physical validation yet. |
| OxygenOS 8.1 and other untested legacy firmware | No validated FBE profile. OxygenOS 8.1 was inspected offline for the OnePlus 6 only. |

On the OnePlus 6T, continuous file-manager scrolling on the integrated V59 build measured about **56 FPS on 4.9** and **54.5 FPS on 4.19**. These measurements are specific to the tested device and workloads, not a guarantee of a fixed 60 FPS.

Full payload OTAs have been verified on the listed OxygenOS and custom ROM configurations. Incremental OTAs, legacy block OTAs and unusual partition layouts need additional testing. V69 diagnostic mode was tested on a physical 6T using a deliberately failing fstab generator: the diagnostic screen and ADB remained available, userdata was not mounted, and the screen-lock gesture worked. The unmodified production image was restored afterward. Synchronous scanout on the stock Pie kernel was tested during development.

## Fastbootd

On a recognized dynamic layout, reboot to fastbootd and use `fastboot getvar is-userspace` to distinguish it from bootloader fastboot. Both use USB identity `18D1:D00D` on this project. V75 passed real flash and complete SHA-256 readback of `vendor_b`, `boot_b`, `dtbo_b`, `vbmeta_b`, `abl_b`, `tz_b`, `xbl_b` and `xbl_config_b` using their original contents on the physical 6T. This is not a bootloader downgrade test. Avoid writing raw physical backing partitions as though they were logical partitions.

## Building

See [BUILD-FAJITA.md](BUILD-FAJITA.md) for the Linux build instructions, source staging, artifact verification and kernel provenance.

## Credits

- [OrangeFox Recovery Project](https://gitlab.com/OrangeFox)
- [Team Win Recovery Project](https://github.com/TeamWin)
- [Wishmasterflo](https://github.com/Wishmasterflo/ofox_fajita) — original device tree
- [SDM845 kernel source](https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff) — 4.19 kernel source reference
- [Magisk](https://github.com/topjohnwu/Magisk) and [APatch](https://github.com/bmax121/APatch) — optional root add-ons

This project is unofficial and is not affiliated with OnePlus. Upstream licenses and third-party distribution terms apply.
