# Legacy encryption compatibility

This directory contains production source transformations and runtime scripts for the verified OxygenOS crypto profiles. The historical directory name refers to the original Android 9 compatibility work; it also covers the tested Android 10 and 11 paths.

The runtime identifies the installed stock ROM using exact system/vendor/manifest hashes and reads the real installed OS version and security patch levels. It selects the appropriate authenticated Keymaster path and stages matching Pie HAL files from the installed ROM into recovery RAM. Existing keys and filesystem policy references are verified; incompatible or unknown legacy profiles are rejected rather than guessed. The regular modern-ROM crypto path remains available for Android 12 and newer.

Source transforms also handle credential UI, 3×3–6×6 pattern grids, backup/restore filesystem checks, digest verification, raw backup accounting and OpenRecoveryScript command status. These changes do not bypass the user's credentials or hardware-backed authentication.

Enable the production stage with `ORANGEFOX_UNIFIED=1 ORANGEFOX_LEGACY_RUNTIME=1`. Build order and reproducibility are checked by the top-level source replay verifier. The CPU renderer is independent of these compatibility profiles.

Physical validation is summarized in the root README. OxygenOS 8 and unrecognized legacy firmware are not validated FBE targets.
