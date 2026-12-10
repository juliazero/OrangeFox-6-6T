# Hardware validation

The following summarizes testing on a physical OnePlus 6T. Earlier results are not automatically a guarantee for every ROM version or subsequent build.

| Configuration | Validation |
| --- | --- |
| OxygenOS 9.0.17 | V66: full OTA and automatic recovery reinstallation. V68: native 4.9.106 boot, DE and CE decryption (no credential and PIN), MTP and Format Data with active legacy crypto services. Earlier candidates also passed pattern, password and backup/restore. V73: clean EXT4 format, FBE and successful migration to OxygenOS 11 without formatting. |
| OxygenOS 10.3.12 | FBE, MTP and backup/restore passed on earlier candidates with the stock 4.9.179 kernel. Not fully retested on V75. |
| OxygenOS 11.1.2.2 | Password, PIN, pattern, MTP, backup/restore and full OTA passed on earlier candidates, including the stock 4.9.227 kernel. V73: successful upgrade from OxygenOS 9 on EXT4, recovery boot and decryption with the original password. |
| LineageOS 16.0 / Android 9 (nightly, 2020-03-26) | V99: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 17.1 / Android 10 (nightly, 2021-04-22) | V101: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 18.1 / Android 11 (nightly, 2022-04-21) | V101: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 19.1 / Android 12 (nightly, 2022-12-29) | V101: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 20.0 / Android 13 (nightly, 2024-02-13) | V101: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 21.0 / Android 14 (nightly, 2024-12-24) | V101: physical recovery and successful user 0 decryption confirmed in archived device logs. |
| LineageOS 22.2 / Android 15 (official, 2026-12-01) | V106: native 4.9 boot, FBE V1 probe and PIN decryption, ADB/MTP, explicit Format Data on incompatible ext4. V107: unified ZIP installation on both slots with intact data mounts and root add-ons. Earlier builds passed full OTA. |
| LineageOS 23.2 / Android 16 (unofficial, 2026-02-22) | V104: clean FBE V2 install, native 4.19 recovery, DE/CE decryption, ADB/MTP; OTA to LOS 24 with the original PIN and verified test-file digest. |
| LineageOS 24.0 / Android 17 (unofficial, 2026-11-16) | V104: FBE V2 and OTA from LOS 23.2 with preserved data. V78: 4.19.325 temporary boot, PIN decryption, ZIP reinstallation, preserved internal storage mounts, Android boot and installed recovery boot with PIN decryption. Compact LZMA ramdisk for the verified kernel/DTB combination; offline clean-image installation and reinstallation passed. |
| crDroid 11.12 / Android 15 (2025-12-24) | V65/V66: SquashFS vendor support, native recovery boot, ROM detection and FBE with kernel 4.9, including KernelSU Next. Full OTA tested during development. V75: fastbootd logical vendor flash, physical and critical firmware flash, SHA-256 readback and recovery reboot verified. Earlier FBE results require a ROM-compatible userdata installation. |
| DerpFest 17 / Android 17 | V63/V64: static A/B OTA, native recovery boot, ROM detection and FBE with pattern. |
| Evolution X 17 / Android 17 (12.3, 2026-10-29) | V59: FBE, 6×6 pattern, full A→B OTA, automatic recovery reinstallation, Android boot and installed recovery boot. V63: ROM release detection, both-slot Super backup and inactive restore. V62: active restore and invalid-backup rejection. |
| OnePlus 6 (enchilada) | Device detection and packaging support; no physical validation yet. |
| OxygenOS 8.1 and other untested legacy firmware | No validated FBE profile. OxygenOS 8.1 was inspected offline for the OnePlus 6 only. |

On the OnePlus 6T, continuous file-manager scrolling on the integrated V59 build measured about **56 FPS on 4.9** and **54.5 FPS on 4.19**. These measurements are specific to the tested device and workloads, not a guarantee of a fixed 60 FPS.

Full payload OTAs have been verified on multiple listed OxygenOS and custom ROM configurations; the exact scope varies by build. Incremental OTAs, legacy block OTAs and unusual partition layouts need additional testing. V69 diagnostic mode was tested on a physical 6T using a deliberately failing fstab generator: the diagnostic screen and ADB remained available, userdata was not mounted, and the screen-lock gesture worked. The unmodified production image was restored afterward. Synchronous scanout on the stock Pie kernel was tested during development.

## Current UI candidate (V127)

On OnePlus 6T with kernel 4.19: boot, FBE unlock, corrected accent rendering, maintainer avatar, battery icon and glyph clipping verified. Password field bounds were verified from runtime theme variables, but the password entry screen still needs a visual test. MTP reported a driver startup warning; a file-transfer test on this candidate is pending. The 4.9 image was built but not boot-tested. These results do not replace testing the exact release ZIP on both supported devices.
