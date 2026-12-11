#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
sed "s@/data/adb/@$w/@g; s@/system/bin/sh@/bin/bash@g" unified-root-dispatch.sh > "$w/dispatch"
source "$w/dispatch"
id(){ echo 0; }
getprop(){ echo 1; }
unzip(){
    cat <<'EOF'
echo '- Choose recovery installation slots'
echo '- Active slot (A)' >&2
sleep 0.1
echo '- Selected boot slots: _a'
exit "$MOCK_RESULT"
EOF
}
for mode in magisk apatch ksu direct; do
    for result in 0 42; do
        export MOCK_RESULT="$result"
        if (
            if [ "$mode" != direct ]; then
                ui_print(){ printf 'UI: %s\n' "$*"; }
            fi
            op6xt_android_dispatch mock.zip
        ) > "$w/$mode.$result" 2>&1; then
            [[ "$result" = 0 ]]
        else
            [[ "$result" != 0 ]]
        fi
        prefix=
        [ "$mode" = direct ] || prefix='UI: '
        grep -Fx -- "$prefix- Choose recovery installation slots" "$w/$mode.$result"
        grep -Fx -- "$prefix- Active slot (A)" "$w/$mode.$result"
        grep -Fx -- "$prefix- Selected boot slots: _a" "$w/$mode.$result"
        [[ -z "$(find "$w" -type d -name 'orangefox-entry.*')" ]]
    done
done
echo ROOT_MANAGER_LIVE_OUTPUT_PASS
