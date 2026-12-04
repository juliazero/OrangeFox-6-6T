# OrangeFox Recovery for OnePlus 6 and 6T

Unified OrangeFox R12.0 recovery based on the Android 12.1 recovery source tree. One installer supports both **OnePlus 6 (enchilada)** and **OnePlus 6T (fajita)**, with separate temporary-boot images for the two kernel generations.

This is an unofficial build, based on [Wishmasterflo/ofox_fajita](https://github.com/Wishmasterflo/ofox_fajita). Physical testing is currently limited to the OnePlus 6T.

## Features

- Native A/B and retrofit dynamic partition support, including full payload OTA installation and automatic recovery reinstallation on the updated slot.
- Runtime device, ROM, storage layout and encryption detection; no separate device-specific ZIPs.
- File-based encryption with validated OxygenOS 9/10/11 compatibility profiles and upstream decryption for newer Android ROMs.
- Automatic PIN/password detection and support for 3×3 through 6×6 unlock patterns where supported by the installed ROM.
- CPU-only ARM64 NEON rendering and asynchronous DRM presentation, targeting 60 FPS. Time-based kinetic scrolling; synchronous 30 FPS fallback if asynchronous commits are unavailable.
- Backup and restore checks, MTP, and optional Magisk and APatch install/uninstall add-ons.
- Complete, slot-specific retrofit Super backups with mandatory SHA-256 verification before and after restore.
- Automatic backup names use the detected ROM name and release version when available.

## Downloads

Obtain the build artifacts from the [GitHub Actions workflow](../../actions/workflows/build.yml) or a published release when available.

| File | Purpose |
| --- | --- |
| `OrangeFox-OP6xT.zip` | Install or update recovery from an existing compatible recovery. Preserves each slot's ROM kernel and native first-stage ramdisk. |
| `OrangeFox-OP6xT-4.9.img` | Temporary boot on compatible legacy 4.9-kernel firmware (such as stock OxygenOS 11 on the 6T). |
| `OrangeFox-OP6xT-4.19.img` | Temporary boot on compatible 4.19-kernel ROMs. |
| `SHA256SUMS` | Verify downloaded artifacts before use. |

The kernel used for temporary boot must be compatible with the **active slot's firmware and ROM**. A 4.9 image is not interchangeable with a 4.19 image.

## Installation

Back up important data and the boot images for both slots before installing. An unlocked bootloader is required for temporary boot.

1. Choose the recovery image matching the active ROM's kernel generation.
2. Enter the bootloader and temporarily boot the image with `fastboot boot OrangeFox-OP6xT-4.19.img` (or the 4.9 image where appropriate).
3. From a compatible recovery, install `OrangeFox-OP6xT.zip` to install or update OrangeFox persistently. The generated installer ZIP is unsigned; if necessary, disable ZIP signature verification for this specific trusted, checksum-verified file.
4. Reboot to recovery and verify that it starts and can access the expected storage.

Do **not** flash the temporary-boot IMG directly to the boot partition. The installer repacks the ROM boot images instead. Installing recovery can overwrite an existing root installation; reinstall root separately if required. The installer does not format userdata, modify DTBO, or convert the partition layout. Switching between ROMs with different userdata encryption requirements may require a separate ROM-specific clean installation.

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
| OxygenOS 9 | Legacy FBE path tested in development; final candidate regression pending. |
| OxygenOS 10 | FBE, MTP and backup/restore tested in earlier candidates; final candidate regression pending. |
| OxygenOS 11.1.2.2 | Password, PIN, pattern, MTP, backup/restore and full OTA tested in earlier candidates. V59 4.9 renderer and recovery boot verified. Native legacy userdata regression on V59 pending. |
| Evolution X 17 / Android 17 (12.3, 2026-10-29) | V59: FBE, 6×6 pattern, full A→B OTA, automatic recovery reinstallation, Android boot and installed recovery boot verified. V63: ROM release detection, both-slot Super backup, active and inactive Super restore, and invalid-backup rejection verified (active restore and rejection on V62). |
| OnePlus 6 (enchilada) | Supported by device detection and packaging; no physical validation yet. |
| OxygenOS 8 and other untested legacy firmware | Not supported as a validated FBE configuration. |

On the OnePlus 6T, continuous file-manager scrolling on the integrated V59 build measured about **56 FPS on 4.9** and **54.5 FPS on 4.19**. These measurements are specific to the tested device and workloads, not a guarantee of a fixed 60 FPS.

Full payload OTAs are verified on the tested OxygenOS 11 and Evolution X configurations. Other ROMs, incremental OTAs, legacy block OTAs and unusual partition layouts need additional testing. The synchronous DRM fallback is implemented but has not been exercised on the physical test device.

## Building

See [BUILD-FAJITA.md](BUILD-FAJITA.md) for the Linux build instructions, source staging, artifact verification and kernel provenance.

## Credits

- [OrangeFox Recovery Project](https://gitlab.com/OrangeFox)
- [Team Win Recovery Project](https://github.com/TeamWin)
- [Wishmasterflo](https://github.com/Wishmasterflo/ofox_fajita) — original device tree
- [SDM845 kernel source](https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff) — 4.19 kernel source reference
- [Magisk](https://github.com/topjohnwu/Magisk) and [APatch](https://github.com/bmax121/APatch) — optional root add-ons

This project is unofficial and is not affiliated with OnePlus. Upstream licenses and third-party distribution terms apply.
