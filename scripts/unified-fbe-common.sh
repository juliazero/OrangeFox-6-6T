#!/system/bin/sh
# Shared, read-only filesystem and FBE helpers for boot and OTA.
# BusyBox blkid does not implement -s/-o.
fs_type() {
  blkid "$1" 2>/dev/null | sed -n 's/.*[[:space:]]TYPE="\([^"]*\)".*/\1/p' | head -n 1
}
mount_ro() {
  case "$1" in
    ext4) mount -t ext4 -o ro,noload "$2" "$3";;
    erofs|squashfs) mount -t "$1" -o ro "$2" "$3";;
    *) return 1;;
  esac
}
fbe_version() {
  case "$1" in
    *:v2|*:v2+*) echo v2;;
    ice|ice:*|*:v1|*:v1+*) echo v1;;
    *) echo unknown;;
  esac
}
