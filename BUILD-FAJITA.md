# Building unified OrangeFox OP6xT

The project uses the OrangeFox Android 12.1 source tree and a single internal fajita build product. Packaging creates two kernel variants and a shared installer. The target device is determined at runtime.

## Linux build

Use a non-root Linux host with Python 3.10+, Git, Android repo, JDK 11, ccache and the Android build dependencies listed in [the CI workflow](.github/workflows/build.yml). Allow at least 60 GB for a fresh source checkout, plus space for intermediate build files.

```sh
export ORANGEFOX_UNIFIED=1
export ORANGEFOX_LEGACY_RUNTIME=1
export ORANGEFOX_JOBS=4
bash build-local.sh "$HOME/fox_12.1" fajita 4.9
python3 scripts/verify_source_replay.py "$HOME/fox_12.1"
python3 scripts/package_unified.py build-output/fajita/4.9 prebuilt build-output/OP6xT
python3 scripts/verify_images.py build-output/OP6xT 4.9 --only OrangeFox-OP6xT-4.9.img
python3 scripts/verify_images.py build-output/OP6xT 4.19 --only OrangeFox-OP6xT-4.19.img
(cd build-output/OP6xT && sha256sum -c SHA256SUMS)
```

The unified build enables the legacy compatibility runtime by default. Keep the environment variable set for packaging, so the legacy runtime verifier also runs. Setting `ORANGEFOX_INCREMENTAL=1` reuses the device's intermediate output directory. Optional static analysis can be configured through the GitHub Actions workflow. Use a separate clean checkout for non-unified builds.

The sync helper fetches the OrangeFox 12.1 branch. Source transformations validate their upstream anchors and stop on unexpected source changes. The replay verifier reconstructs original files from the local upstream Git commits, applies all production transforms twice, checks byte-for-byte idempotency, and compares them against the staged tree. This tests source reproducibility, not identical build timestamps or a full independent recompilation.

## Source and packaging

- The device configuration derives from Wishmasterflo/ofox_fajita at `be79f86aeec30f2f2c2fb7e02384920990589d49`.
- Kernel 4.9.337: prebuilt inherited from the R12.0 V7 upstream device tree.
- Kernel 4.19.325-cip136-st20-perf-g2f73795de38e: [corresponding SDM845 source reference](https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff), extracted from the tested original LineageOS boot image.
- `kernels.sha256` records the exact prebuilt kernel hashes. Review source availability and applicable redistribution terms before distributing builds.
- `scripts/prepare_unified.py` handles layout, boot image installation and the recovery UI. The retrofit and OTA helpers implement dynamic partition handling, payload-backed missing stock partitions and selected-slot recovery reinstallation.
- `scripts/prepare_legacy_runtime.py` and `scripts/install_legacy_runtime.py` stage verified stock crypto profiles. No vendor SPL is fabricated, and unsupported legacy profiles fail closed.
- `scripts/prepare_cpu_rendering.py` stages the CPU NEON renderer, frame scheduling, scoped CPU affinity, kinetic scrolling and synchronized asynchronous DRM scanout.
- Diagnostic startup keeps the built-in UI available on partition discovery failure. The Pie-specific format guard releases isolated crypto-service mounts before formatting. The Pie DE stage uses the existing Keymaster HAL for verified legacy DE key blobs on the stock OOS 9 kernel, without modifying on-disk key blobs or changing CE credential validation.
- The Super backup/restore stages register the complete slot-specific retrofit group, require SHA-256 sidecars and restore using exclusive block access with readback verification. ROM version detection reads distribution-specific installed build properties.
- Root add-ons are fetched from pinned official release assets, checked by SHA-256, and packaged without automatic root installation.
- The packager verifies boot header v1 IDs, kernel LZMA support, 64 MiB image limits and the legacy runtime. Both images contain the same ramdisk. The installer checks both slots before writing and verifies boot image readback. A two-slot write is not atomic; keep independent backups.

The build does not automatically publish a release or flash a phone. Local hardware diagnostics and development logs are excluded from Git.

## Validation scope

See the [README](README.md#compatibility-and-validation). V64 passed a clean full local build in an independent source checkout. V65–V69 passed incremental compilation, both kernel image checks and unified ZIP verification. V69 source replay covers 71 upstream files, with byte-identical repeated staging. V69 diagnostic-mode lockscreen dismissal was physically verified on fajita. No physical enchilada test or GitHub Actions run of this final candidate has been completed.
