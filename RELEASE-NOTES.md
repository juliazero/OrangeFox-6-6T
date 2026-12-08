## OrangeFox OP6xT

- Dynamic FBE V1/V2 policy detection; explicit incompatible filesystem and policy safeguards.
- Warn about security patch downgrades and target-ROM encryption incompatibility during A/B installation.
- Consolidated boot repacking and read-only filesystem helpers; removed unused vendor_boot installer branches.
- Experimental unified Android installation entry for Magisk, APatch and KernelSU. Android mode writes only the running slot when idle, or the updated slot after OTA before reboot, with a verified backup and preflight. Existing root may need reinstallation.
- Preserve recovery settings when installing the ZIP. Keep the optional root add-ons available after an Android installation.
- Automatically version the ZIP, both IMG files, installer banners, module metadata and SHA256SUMS using the release workflow input.

Validated on a physical OnePlus 6T: V106 FBE V1 and incompatible ext4 handling, V104 OTA Android 16 to 17 with preserved encrypted data, V107/V108 recovery ZIP installation to both slots and verified read-only repack via BusyBox. Root-manager app installation and physical OnePlus 6 validation remain pending.

---

This is an unofficial unified OrangeFox R12.0 build for OnePlus 6 (enchilada) and OnePlus 6T (fajita).

### Changes

- Fixed a boot failure after installing the recovery ZIP on LineageOS 24.0 (November 2026, verified 4.19.325 kernel). The installer uses LZMA for that verified kernel/DTB combination to keep the boot image compact.
- Fixed internal storage disappearing from the file manager after recovery installation by preserving existing data and internal storage mounts.
- Preserved verified stock OxygenOS SAR boot layouts across repeated recovery installations.
- One installer for both devices, preserving each slot's ROM kernel, DTB, boot header and native first-stage ramdisk.
- Native A/B and retrofit dynamic partitions, full payload OTA and automatic recovery reinstallation.
- Runtime ROM and encryption detection, validated OxygenOS 9/10/11 encryption profiles, slot-specific Super backup and restore, fastbootd, MTP and optional root add-ons.

### Validation

On a physical OnePlus 6T running the November 16, 2026 LineageOS 24.0 build: temporary recovery boot, PIN decryption, ZIP reinstallation, preservation of decrypted storage, Android boot, installed recovery boot and PIN decryption passed. Offline installation and reinstallation checks also passed against clean LineageOS 24, OxygenOS 11 and crDroid boot images.

### Installation

Follow [the README](https://github.com/juliazero/OrangeFox-6-6T#installation). Verify SHA256SUMS, choose the temporary-boot IMG matching your active ROM kernel, and install the unified ZIP from recovery. Do not flash the temporary-boot IMG directly to boot. Back up both slots and important data first. Recovery installation can replace existing root modifications.

### Compatibility

Physical validation is limited to OnePlus 6T. OnePlus 6 and OxygenOS 8.1 remain unverified on hardware. Older ROM tests were performed on earlier candidates; they do not establish exhaustive coverage of every ROM, firmware or kernel revision. The LOS 24 compression fix currently matches the tested kernel/DTB combination; other kernels retain their native ramdisk compression.
