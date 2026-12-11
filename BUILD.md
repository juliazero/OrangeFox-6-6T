# Building unified OrangeFox OP6xT

The shared OnePlus 6/6T tree is materialized into the Android product selected by the build script. Unified packaging currently uses fajita as the internal compilation target; enchilada is also supported by the device configuration generator. Packaging creates two kernel variants and a shared installer. The target device is determined at runtime.

## Linux build

Use a non-root Linux host with Python 3.10+, Git, Android repo, JDK 11, ccache, BusyBox and the Android build dependencies listed in [the CI workflow](.github/workflows/build.yml). Allow at least 60 GB for a fresh source checkout, plus space for intermediate build files.

```sh
export ORANGEFOX_UNIFIED=1
export ORANGEFOX_LEGACY_RUNTIME=1
export ORANGEFOX_JOBS=4
bash build-local.sh "$HOME/fox_12.1" fajita 4.9
python3 scripts/verify_source_replay.py "$HOME/fox_12.1"
python3 scripts/package_unified.py build-output/fajita/4.9 prebuilt build-output/OP6xT
python3 scripts/verify_images.py build-output/OP6xT 4.9 --only OrangeFox-R12.0-v1.0.0-OP6xT-4.9.img
python3 scripts/verify_images.py build-output/OP6xT 4.19 --only OrangeFox-R12.0-v1.0.0-OP6xT-4.19.img
(cd build-output/OP6xT && sha256sum -c SHA256SUMS)
```

The unified build enables the legacy compatibility runtime by default. Keep the environment variable set for packaging, so the legacy runtime verifier also runs. Setting `ORANGEFOX_INCREMENTAL=1` reuses the device's intermediate output directory. Optional static analysis can be configured through the GitHub Actions workflow. Use a separate clean checkout for non-unified builds.

The root configuration uses the neutral op6xt template. The generator produces the actual Android product and device paths without duplicating the tree. The sync helper fetches the OrangeFox 12.1 branch. Source transformations validate their upstream anchors and stop on unexpected source changes. The replay verifier reconstructs original files from the local upstream Git commits, applies all production transforms twice, checks byte-for-byte idempotency, and compares them against the staged tree. This tests source reproducibility, not identical build timestamps or a full independent recompilation.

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
- The unified ZIP dispatches Android installations through Magisk's update-binary or the root manager's customize.sh. Ordinary recovery installs target only the booted slot; automatic reflash after OTA targets only the verified changed inactive slot. Android selects the running slot when idle or the next slot after a completed OTA. It requires a verified persistent backup, consistent OTA/slot state and a final pre-write check. No root module overlay is installed.
- `bash scripts/test_unified_helpers.sh` exercises FBE parsing, mocked OTA/slot safety checks, kernel IKCONFIG parsing with both native and BusyBox strings, and boot-layout/working-size checks. Packaging runs this test, validates generated shell syntax and checks the actual shared runtime scripts inside both ramdisks.
- The packager verifies boot header v1 IDs, kernel LZMA support, 64 MiB image limits and the legacy runtime. Both images contain the same ramdisk. The installer checks the selected slot before writing and verifies boot image readback. The build compiles a statically linked ARM64 fast LZMA encoder using the bundled AOSP 7-Zip SDK; package verification ensures both images and the ZIP contain identical helper bytes. Keep independent boot backups.

The normal build does not automatically publish a release or flash a phone. Local hardware diagnostics and development logs are excluded from Git.

## Validation scope

See [hardware validation](docs/VALIDATION.md). V64 passed a clean full local build in an independent source checkout. V65–V75 passed incremental compilation, both kernel image checks and unified ZIP verification. V75 source replay covers 71 upstream files, with byte-identical repeated staging. V69 diagnostic-mode lockscreen dismissal was physically verified on fajita. No physical enchilada test has been completed. V73 passed the OOS 9 to 11 migration on EXT4. V75 passed fastbootd writes and readback on eight logical, physical and critical partitions; see the validation document for scope.

## Release workflow

Open Actions → Prepare OrangeFox release → Run workflow on the android-12.1 branch.

- **version_mode**: patch (default), minor, major or manual. Automatic increments use the highest stable SemVer among existing tags and reserved release names (including drafts). Before any stable release, patch promotes the highest preview version core (or the default local version if none exists); minor and major increment that core. For example, with v1.0.0-beta.2 only, patch selects 1.0.0.
- **version**: used only in manual mode; enter a version without a leading v, for example 1.0.0-beta.1 or 1.0.0. The release tag is v followed by the version. The selected version is passed to the packager and determines all three asset names, both installer banners and module metadata, including a calculated versionCode. Pre-release suffixes alpha.N, beta.N and rc.N (N=1..29) are supported. The default local build version is defined in scripts/release_version.py. This is the distribution version, separate from the upstream OrangeFox R12.0 version displayed by recovery.
- **action**: artifact (build only), draft (default, review before publication), or publish (create and publish after all checks).
- **prerelease**: off by default; automatically enabled for alpha, beta and RC suffixes. Optional for numeric-only versions.

The workflow calls the same build used for normal CI and verifies all three recovery images/archives against the SHA256SUMS manifest before creating a release at the exact built commit. Existing tags/releases are never overwritten. Release notes are generated from non-merge commit subjects since the previous reachable release tag, followed by the installation link. Use concise, descriptive commit subjects. A draft can be published later from GitHub Releases without rebuilding.
