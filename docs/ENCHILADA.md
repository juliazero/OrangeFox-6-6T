# OnePlus 6 (enchilada) crypto compatibility

The unified recovery selects Keymaster 3.0 on project 17819, and retains the
existing Keymaster 4.x path on project 18801 (fajita). The two kernels share
the same ramdisk. Physical validation of the new enchilada backend is pending.

| ROM | Vendor / backend | Status |
| --- | --- | --- |
| OxygenOS 5.1.11 (Android 8.1) | Oreo KM3, ICE/FBE v1 | Not yet tested |
| OxygenOS 9.0.9 | Pie KM3, ICE/FBE v1 | Not yet tested |
| OxygenOS 10.3.12 | Q KM3 | Not yet tested |
| OxygenOS 11.1.2.2 | R KM3 | Not yet tested |
| LineageOS 16.0 | Verified OOS 9 vendor | Not yet tested |
| LineageOS 17.1 | Verified OOS 10 vendor | Not yet tested |
| LineageOS 18.1 | Verified OOS 11 vendor | Not yet tested |
| LineageOS 15.1 | Source fstab matches OOS 5.1.11 | Source-only, not enabled |
| Android 12–17 | Packaged modern KM3, verified HAL identity | Not yet tested |

The exact source ZIPs and extracted metadata hashes are recorded in
[scripts/legacy-pie/enchilada-sources.json](../scripts/legacy-pie/enchilada-sources.json).
Older LineageOS ZIPs do not include vendor; an exact system/vendor combination
is necessary. Other combinations are not implicitly trusted.

The legacy backend stages verified vendor binaries and their QTI dependencies
in RAM and uses a private mount namespace. FBE key retrieval uses the hardware
Keymaster service and genuine Gatekeeper authorization where required.
The existing policy/reference checks and key-upgrade protections remain active.
Unsupported key formats, missing services, or mismatched bundles fail closed;
successful startup does not imply successful credential-encrypted storage access.
