Unified unofficial OrangeFox R12.0 for OnePlus 6 (enchilada) and OnePlus 6T (fajita).

This update fixes repeat installation of OrangeFox on verified stock OxygenOS SAR boot images. The installer now recognizes already-installed OP6xT recovery while checking the original stock kernel, DTB and normalized boot header. Offline regression passed for OxygenOS 9, 10 and 11; physical ZIP reinstall validation is pending.

- One installer for both devices, preserving the ROM kernel and native first-stage ramdisk.
- Native A/B and retrofit dynamic partitions, full payload OTA and automatic recovery reinstallation.
- Verified OxygenOS 9/10/11 encryption profiles; stock Format Data defaults to EXT4 for recognized profiles.
- Slot-specific Super backup and restore, CPU-only rendering, MTP and optional root add-ons.
- Fastbootd with automatic Windows driver matching and verified logical/physical partition flashing.

**Installation:** follow [the README](https://github.com/juliazero/OrangeFox-6-6T#installation). Choose the temporary-boot IMG matching your active ROM kernel, then install the ZIP from recovery. Do not flash the temporary-boot IMG directly to boot. Verify SHA256SUMS before installing.

**Testing scope:** physical validation on OnePlus 6T only. OxygenOS 8.1 and OnePlus 6 remain unverified. Earlier candidate results are not exhaustive regression coverage of this release. Fastbootd write/readback tests used original images of the same partitions, not a bootloader downgrade.
