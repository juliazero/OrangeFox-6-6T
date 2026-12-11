#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
sed 's@/system/bin/sh@/bin/bash@g; s@/tmp/op6xt-install\.@'"$w"'/op6xt-install.@g' unified-install-slots.sh > "$w/wrapper"
export EX_DIR="$w"
touch "$w/magiskboot" "$w/recovery.img"
echo dummy > "$w/op6xt-fast-lzma"
cat > "$w/op6xt-repack.sh" <<'EOF'
echo 'OP6xT progress: Slot _a: reading original boot'
echo 'diagnostic details only' >&2
sleep 0.1
echo 'OP6xT progress: Compressing recovery ramdisk (lzma); this may take a while'
echo 'OP6xT: skipping incompatible inactive slot _b; original left untouched'
echo 'OP6xT: verified boot_a'
if [ "$MOCK_RESULT" = missing ]; then exit 0; fi
echo 'OP6xT: recovery installed on _a'
exit "$MOCK_RESULT"
EOF
ui_print() { echo "UI: $*"; }
abort() { echo "ABORT: $*"; exit 1; }
source "$w/wrapper"
for outcome in 0 42 missing; do
    export MOCK_RESULT="$outcome"
    if (AB_Install_Recovery 0) > "$w/ui.$outcome" 2>&1; then
        [[ "$outcome" == 0 ]]
    else
        [[ "$outcome" != 0 ]]
    fi
    grep -F 'UI: - Slot _a: reading original boot' "$w/ui.$outcome"
    grep -F 'UI: - Compressing recovery ramdisk' "$w/ui.$outcome"
    ! grep -F 'UI: diagnostic details only' "$w/ui.$outcome"
    [[ -z "$(find "$w" -name 'op6xt-install.status.*')" ]]
done
grep -F 'UI: - recovery installed on _a' "$w/ui.0"
! grep -F 'UI: - recovery installed on _a' "$w/ui.42"
grep -F 'ABORT:' "$w/ui.42"
grep -F 'ABORT:' "$w/ui.missing"
echo INSTALLER_PROGRESS_PASS
