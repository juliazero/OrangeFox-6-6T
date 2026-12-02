# Experimental OrangeFox for OnePlus 6T
Base: Wishmasterflo/ofox_fajita android-12.1, commit be79f86aeec30f2f2c2fb7e02384920990589d49.
Kernel: LineageOS 24.0-20261116, 4.19.325-cip136-st20-perf-g2f73795de38e, extracted from verified unmodified Magisk backup (SHA1 2f302d82972b7eec401cf68b2e6a164b16c9e963). Kernel+DTB SHA256 c8a1756cced134b318087b3f66239e896bb9085949d905869287bc3d9ece3029.
Changes: use stock 4.19 kernel/DTB, gzip ramdisk, current ROM FBE v2 userdata flags, vanilla build. Preserve upstream platform version override until full build and decryption tests. No changes to phone.
Build on a non-root Linux host with Android build dependencies and repo:
`bash build-local.sh /absolute/path/fox_12.1`
Uncompiled and untested. Do not flash both slots; test image first. Current recovery may not decrypt Android 17 despite matching FBE flags. Full build source and kernel source should accompany public distribution. diagnostics/ is intentionally excluded.

## Device variants and GitHub Actions
The workflow compiles separate fajita and enchilada outputs. The shared kernel
comes from the OP6 series LineageOS kernel repository:
https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff
The common SDM845 device configuration uses Image.gz-dtb and separate DTBO.
The extracted kernel/DTB is verified on fajita only; enchilada compatibility
is experimental. The generator changes device identifiers, model, UI offsets
and installer allowlist. It must not be used to cross-flash boot images.
Run locally: bash build-local.sh /absolute/path/fox_12.1 enchilada
Both builds are untested. Do not publish or flash before reviewing the artifacts.
