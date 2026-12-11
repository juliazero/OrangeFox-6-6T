#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source <(sed -n '/^cpio_entry_meta() {$/,/^prepare() ($/p' unified-repack.sh | sed '$d')
entry=first_stage_ramdisk
line=$(printf 'drwxr-xr-x\t0\t0\t0 B\t0:0\t%s\n' "$entry")
[[ "$(printf '%s\n' "$line" | cpio_entry_meta "$entry")" == 'drwxr-xr-x 0 0' ]]
if printf '%s\n%s\n' "$line" "$line" | cpio_entry_meta "$entry"; then exit 1; fi
if printf '%s\n' "$line" | cpio_entry_meta missing; then exit 1; fi
for row in 'drwxr-xr-x 755' '-rw-r--r-- 644' '-rwx------ 700' '---------- 000'; do
 read -r mode octal <<< "$row"
 [[ "$(permission_octal "$mode")" == "$octal" ]]
done
for mode in 'lrwxrwxrwx' '-rwsr-xr-x' '-rw-r--r-' 'drwxr-xr-xX'; do
 if permission_octal "$mode"; then exit 1; fi
done
echo LINEAGE_RECOVERY_METADATA_PARSER_PASS