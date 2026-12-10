# OrangeFox Recovery for OnePlus 6 / 6T

Unofficial unified OrangeFox R12.0 recovery for:

| Device | Codename |
| --- | --- |
| OnePlus 6 | `enchilada` |
| OnePlus 6T | `fajita` |

One installer for both devices, with temporary-boot images for kernels 4.9 and 4.19. Supports A/B and retrofit dynamic partitions, FBE, backups, MTP and OTA installation.

[**Download latest release**](../../releases/latest) · [OrangeFox Wiki](https://wiki.orangefox.tech/)

## Installation

1. Back up important data before unlocking the bootloader (unlocking erases data). Use an unlocked bootloader, keep a backup of both boot images, and verify the downloaded files against SHA256SUMS.
2. Choose the IMG matching your active ROM's kernel (4.9 or 4.19).
3. Temporarily boot it using `fastboot boot <image>.img`.
4. Install the unified ZIP from recovery, then reboot to recovery.

Do not flash the temporary-boot IMG directly to the boot partition. Installing recovery may replace root modifications. The current unofficial ZIP is unsigned; verify its checksum before installing.

See [installation details](docs/INSTALLATION.md) for experimental Android root-manager installation, encryption compatibility, Super backup/restore and fastbootd.

## Compatibility

Tested on OnePlus 6T with OxygenOS 9-11 and custom ROMs spanning Android 9-17 (LineageOS 16.0-24.0). OnePlus 6 support is not yet physically verified. See [experimental enchilada profiles](docs/ENCHILADA.md). See [hardware validation](docs/VALIDATION.md) for exact test coverage.

## Development

[Build instructions](BUILD.md) · [Issues](../../issues)

## Credits

- [OrangeFox Recovery Project](https://gitlab.com/OrangeFox) and [TeamWin](https://github.com/TeamWin)
- [Wishmasterflo](https://github.com/Wishmasterflo/ofox_fajita) — original device tree
- [SDM845 kernel source](https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff)
- [Magisk](https://github.com/topjohnwu/Magisk) and [APatch](https://github.com/bmax121/APatch)

Upstream licenses and third-party distribution terms apply.
