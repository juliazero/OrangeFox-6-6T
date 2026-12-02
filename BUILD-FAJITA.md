# Experimental OrangeFox for OnePlus 6 and 6T
Fork base: Wishmasterflo/ofox_fajita android-12.1, commit be79f86aeec30f2f2c2fb7e02384920990589d49.
Four independent builds use the same source tree.
- Kernel 4.9.337: original upstream V7 kernel+DTB, original LZ4 and FBE defaults.
- Kernel 4.19.325-cip136-st20-perf-g2f73795de38e: LineageOS 24.0-20261116 kernel+DTB extracted from the verified original Magisk backup (SHA1 2f302d82972b7eec401cf68b2e6a164b16c9e963), LZ4 ramdisk and FBE v2 configuration from the tested ROM.
- Kernel source for 4.19: https://github.com/edwinMoq/android_kernel_oneplus_sdm845/tree/2f73795de38ea74e353f8d5e80f2440f3cbb54ff
- Hashes: kernels.sha256.
- Device-specific identifiers, UI offsets, and installer allowlists for fajita and enchilada.
- FBE settings correspond to reference ROM configurations, not the kernel version alone. Decryption remains untested.
- The kernel binaries come from fajita. Both enchilada variants require physical validation; no claim of cross-device compatibility.
- Build on Linux: bash build-local.sh /absolute/path/fox_12.1 fajita 4.19
- Actions produces up to four independent artifacts. No release is published automatically.
- Use separate source checkout/output for each kernel or clean the Android build output when switching.
- Never cross-flash boot or DTBO. No phone diagnostics or boot backups are included.
- Review licensing and corresponding kernel source availability before distributing binaries.

## CI efficiency
A single job syncs once and compiles fajita then enchilada, each 4.9 then 4.19,
with shared intermediate output per device and separate final artifacts. The first failure stops the sequence.
A shared 4 GB ccache under the Android source root is writable in the Soong
sandbox and is restored/saved between runs. Only verified images are uploaded.
Manual dispatch supports individual devices/kernels. Full Android source checkout
is not cached across runs; GitHub's default cache quota is shared per repository.

Vanilla configuration keeps A/B payload flashing support enabled and disables legacy all-block OTA support (upstream rejects the combination with VANILLA).

CI defaults to four build workers and skips optional clang-tidy analysis (enable static_analysis in manual dispatch to retain upstream analysis). Resource diagnostics are emitted every minute. Normal compiler errors remain fatal.
