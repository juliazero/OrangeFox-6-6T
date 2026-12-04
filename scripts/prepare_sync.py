"""Make the upstream sync helper CI-friendly without bypassing failures."""
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
s = p.read_text()
old = "repo sync --force-sync -c -j$(nproc --all) --no-clone-bundle --no-tags \"$@\";"
new = """local attempt;
    for attempt in 1 2 3; do
        echo "-- repo sync attempt $attempt/3";
        repo sync --force-sync -c -j4 --no-clone-bundle --no-tags "$@" && return 0;
        df -h .;
        [ "$attempt" = 3 ] || sleep 15;
    done;
    return 1;"""
if old not in s:
    if new not in s:
        raise SystemExit("Upstream repo_sync changed; review before proceeding")
else:
    s = s.replace(old, new, 1)
    p.write_text(s, newline="\n")
