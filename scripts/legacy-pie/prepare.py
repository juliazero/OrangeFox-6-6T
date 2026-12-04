#!/usr/bin/env python3
"""Stage a Pie-only crypto candidate; run on the synced OrangeFox source tree.

This is deliberately opt-in until the matching vendor services, boot kernel,
and writable-data tests have been verified. No partition operations.
"""
from pathlib import Path
import hashlib
import json
import re
import sys

root = Path(sys.argv[1]).resolve()
recipe = Path(__file__).resolve().parent
marker = root / "bootable/recovery/.op6xt-legacy-pie-stage.json"
sources = {}

def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def get(rel):
    if rel not in sources:
        sources[rel] = (root / rel).read_text(encoding="utf-8")
    return sources[rel]

def replace(rel, old, new):
    s = get(rel)
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Legacy Pie upstream mismatch: {rel}: {old[:100]!r}")
    sources[rel] = s.replace(old, new, 1)

def read_hunks(path):
    # Match exact old text instead of trusting diagnostic-tree line offsets.
    # This also tolerates previous unified recovery source patches.
    file = None
    hunk = None
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        if line.startswith("--- a/"):
            if hunk is not None:
                yield file, *hunk
                hunk = None
            file = line[6:].strip()
        elif line.startswith("+++ b/"):
            if line[6:].strip() != file:
                raise ValueError(f"Unexpected rename in {path}")
        elif line.startswith("@@"):
            if hunk is not None:
                yield file, *hunk
            hunk = ([], [])
        elif hunk is not None and line[:1] in (" ", "-", "+"):
            if line[0] != "+":
                hunk[0].append(line[1:])
            if line[0] != "-":
                hunk[1].append(line[1:])
        elif line.strip():
            raise ValueError(f"Unexpected patch line in {path}: {line!r}")
    if hunk is not None:
        yield file, *hunk

def apply_patch(name):
    for rel, old, new in read_hunks(recipe / name):
        replace(rel, "".join(old), "".join(new))

def wrap(rel, start, end, condition):
    s = get(rel)
    if s.count(start) != 1:
        raise SystemExit(f"Missing start in {rel}: {start!r}")
    a = s.index(start)
    b = s.index(end, a) + len(end)
    block = s[a:b]
    indent = "    "
    if not block.startswith(indent):
        raise SystemExit(f"Bad indent in {rel}")
    wrapped = indent + "if (" + condition + ") {\n"
    wrapped += "".join(indent + line if line.strip() else line
                       for line in block.splitlines(keepends=True))
    wrapped += indent + "}\n"
    replace(rel, block, wrapped)

def add_include(rel, header):
    inc = f"#include <{header}>\n"
    if inc in get(rel):
        return
    m = re.search(r"^#include <[^>\n]+>\n", get(rel), re.M)
    if not m:
        raise SystemExit(f"No include anchor: {rel}")
    replace(rel, m.group(), m.group() + inc)

if marker.exists():
    state = json.loads(marker.read_text())
    if all(digest((root / p).read_text(encoding="utf-8")) == h
           for p, h in state.items()):
        print("Legacy Pie candidate already staged")
        raise SystemExit(0)
    raise SystemExit("Previous legacy Pie candidate changed; use a clean synced source tree")

# Compose only the tested key retrieval, policy verification and PIN detection.
# The diagnostic block locking and mount overrides are NOT included.
apply_patch("verified-de-reference.patch")
apply_patch("verified-ce-reference.patch")
apply_patch("authenticated-km4.patch")
apply_patch("credential-quality.patch")
apply_patch("runtime-fstab.patch")

fs = "system/vold/FsCrypt.cpp"
decrypt = "system/vold/Decrypt.cpp"
key = "system/vold/KeyStorage.cpp"
pie = 'android::base::GetProperty("orangefox.op6xt.crypto_profile", "") == "pie"'
for rel in (fs, decrypt, key):
    add_include(rel, "android-base/properties.h")

# V10 authenticated only the installed user 0 with v1 policies. Do not
# silently apply its single-user implementation to a modern ROM or other user.
wrap(fs, "    // Diagnostic-only: test existing global DE authentication without migration,\n",
     "    return false;\ninstall:\n", pie)
# The install label belongs to the ordinary path, outside the Pie branch.
replace(fs, "    install:\n    }\n", "    }\ninstall:\n")
replace(fs,
        "        // Diagnostic-only: test existing global DE authentication without migration,\n"
        "        // creating keys, installing policies, or writing to userdata.\n",
        "        // Reuse and verify the installed Pie DE keys; never generate or migrate them.\n"
        "        if (options.version != 1) return false;\n")
wrap(fs, "    if (user_id != 0 || ce_policy.options.version != 1) return false;\n",
     '    LOG(INFO) << "OP6xT diagnostic: CE policy reference matches";\n', pie)
replace(fs, "            // Diagnostic: preserve installed ROM's CE key directories.\n",
        f"            if (!({pie})) fixate_user_ce_key(directory_path, ce_key_path, paths);\n"
        "            // Preserve the installed Pie key directories.\n")
wrap(fs, "    // Both existing DE keys and their references were already verified.\n",
     '    property_set("twrp.all.users.decrypted", "false");\n    return true;\n', pie)
# The ordinary CE preparation path remains unchanged on other ROMs. Pie's
# existing CE policy has already been checked; avoid chmod/relabel/fixation.
anchor = '\tprintf("Attempting to prepare user storage\\n");\n'
replace(decrypt, anchor,
        f'    if ({pie}) {{\n'
        '        printf("User %i Decrypted Successfully!\\n", user_id);\n'
        '        return true;\n'
        '    }\n' + anchor)

# Guard the optional before dereference for ALL paths, and refuse persistence
# of upgraded Pie blobs only. Keep the upstream non-Pie upgrade behaviour.
anchor = "    // If key blob wasn't upgraded, nothing left to do.\n"
replace(key, anchor, anchor +
        "    if (!opHandle.getUpgradedBlob()) return opHandle;\n"
        f"    if ({pie}) {{\n"
        '        LOG(ERROR) << "OP6xT Pie: refusing to persist upgraded key blob";\n'
        "        return KeymasterOperation();\n"
        "    }\n")
# Prevent the automatic hardware blob upgrade before it reaches vold.
# Check dependency presence before introducing a Rust property call.
rs = "system/security/keystore2/src/security_level.rs"
bp = get("system/security/keystore2/Android.bp")
if '"libkeystore2_system_property-rust"' not in bp:
    raise SystemExit("Check keystore2 system-property dependency before building Pie candidate")
anchor = "            Err(Error::Km(ErrorCode::KEY_REQUIRES_UPGRADE)) => {\n"
replace(rs, anchor, anchor +
        "                if key_id_guard.is_none() &&\n"
        '                    keystore2_system_property::PropertyWatcher::new("orangefox.op6xt.crypto_profile")\n'
        '                        .and_then(|mut p| p.read(|_, value| Ok(value == "pie"))).unwrap_or(false) {\n'
        "                    return Err(Error::Km(ErrorCode::KEY_REQUIRES_UPGRADE))\n"
        '                        .context("OP6xT Pie: automatic BLOB upgrade refused");\n'
        "                }\n")

# The verified diagnostic required these exact two libraries when linking
# recovery. Make them real build dependencies, not a manual relink.
mk = "bootable/recovery/Android.mk"
anchor = "    LOCAL_STATIC_LIBRARIES += libkeymint_support\n"
replace(mk, anchor, anchor +
        "    LOCAL_SHARED_LIBRARIES += android.hardware.keymaster@4.0 libkeymaster4support\n")


# Do not change any file before all exact-source checks have passed.
# Store content hashes for idempotent reruns.
modified = {p: s for p, s in sources.items()
            if not (root / p).exists() or s != (root / p).read_text(encoding="utf-8")}
if '--check' in sys.argv[2:]:
    print('Legacy Pie source preflight OK:', *sorted(modified), sep='\n  ')
    raise SystemExit(0)
for p, s in modified.items():
    (root / p).write_text(s, encoding="utf-8", newline="\n")
marker.write_text(json.dumps({p: digest(s) for p, s in modified.items()},
                             indent=2) + "\n", encoding="utf-8")
print("Staged Pie-only crypto candidate:", *sorted(modified), sep="\n  ")
