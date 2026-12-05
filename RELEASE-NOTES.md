Unified unofficial OrangeFox R12.0 for OnePlus 6 (enchilada) and OnePlus 6T (fajita).

This update fixes recovery ZIP reinstallation on verified stock OxygenOS SAR boot images and preserves the validated boot layout for subsequent installations. ROM kernel, DTB and boot header checks remain in place. The installer also uses a clearer boot image preparation message.

Installation and reinstallation were verified offline against 11 saved boot images, covering OxygenOS 8–11, crDroid, Evolution X and LineageOS. A real ZIP installation on a OnePlus 6T with OxygenOS 11 in slot A and crDroid in slot B completed successfully, with both boot images verified after writing. Boot after that installation has not yet been verified.

- One installer for both devices, preserving the ROM kernel and native first-stage ramdisk.
- Native A/B and retrofit dynamic partitions, full payload OTA and automatic recovery reinstallation.
- Verified OxygenOS 9/10/11 encryption profiles; stock Format Data defaults to EXT4 for recognized profiles.
- Slot-specific Super backup and restore, CPU-only rendering, MTP and optional root add-ons.
- Fastbootd with automatic Windows driver matching and verified logical/physical partition flashing.

**Installation:** follow [the README](https://github.com/juliazero/OrangeFox-6-6T#installation). Choose the temporary-boot IMG matching your active ROM kernel, then install the ZIP from recovery. Do not flash the temporary-boot IMG directly to boot. Verify SHA256SUMS before installing.

**Testing scope:** physical validation on OnePlus 6T only. OxygenOS 8.1 and OnePlus 6 remain unverified. Earlier candidate results are not exhaustive regression coverage of this release. Fastbootd write/readback tests used original images of the same partitions, not a bootloader downgrade.
