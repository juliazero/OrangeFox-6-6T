"""Limit repo-sync concurrency and retry failures without repeating successful syncs."""
from pathlib import Path
import re
import sys

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
pattern = r"(?ms)^repo_sync\(\) \{\n(.*?)^\}"
matches = list(re.finditer(pattern, s))
if len(matches) != 1:
    raise SystemExit("Upstream repo_sync changed; review before proceeding")
body = matches[0].group(1)
new_body = '''    local attempt
    for attempt in 1 2 3; do
        echo "-- repo sync attempt $attempt/3"
        repo sync --force-sync -c -j4 --no-clone-bundle --no-tags "$@" && return 0
        df -h .
        [ "$attempt" = 3 ] || sleep 15
    done
    return 1
'''
if body == new_body:
    sys.exit(0)
# Accept only known upstream or previous project-generated variants.
upstream = {
    '\trepo sync --force-sync -c -j4 --no-clone-bundle --no-tags "$@";\n'
    '#\trepo sync --force-sync -c -j$(nproc --all) --no-clone-bundle --no-tags "$@";\n',
    '\trepo sync --force-sync -c -j$(nproc --all) --no-clone-bundle --no-tags "$@";\n',
    '  repo sync --force-sync -c -j$(nproc --all) --no-clone-bundle --no-tags "$@";\n',
}
previous = '''local attempt;
    for attempt in 1 2 3; do
        echo "-- repo sync attempt $attempt/3";
        repo sync --force-sync -c -j4 --no-clone-bundle --no-tags "$@" && return 0;
        df -h .;
        [ "$attempt" = 3 ] || sleep 15;
    done;
    return 1;
'''
known = upstream | {previous, '\t'+previous,
    '\trepo sync --force-sync -c -j4 --no-clone-bundle --no-tags "$@";\n#\t'+previous}
if body not in known:
    raise SystemExit("Unrecognized repo_sync body; review before proceeding")
s = s[:matches[0].start(1)] + new_body + s[matches[0].end(1):]
p.write_text(s, encoding="utf-8", newline="\n")
print("Configured bounded repo sync retries")
