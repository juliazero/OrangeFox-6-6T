"""Generate concise release notes from the changes since the previous release."""
import argparse
import subprocess
from release_version import Release

INSTALL = "[Installation instructions](https://github.com/juliazero/OrangeFox-6-6T#installation)"

def git(*args):
    return subprocess.check_output(["git", *args], text=True, encoding="utf-8").strip()

def previous_tag(target, tags):
    version = Release(target.removeprefix("v"))
    candidates = []
    for tag in tags:
        if not tag.startswith("v"):
            continue
        try:
            candidate = Release(tag[1:])
        except ValueError:
            continue
        if candidate.version_code < version.version_code:
            candidates.append((candidate, tag))
    if "-" not in version.version:
        stable = [item for item in candidates if "-" not in item[0].version]
        if stable:
            candidates = stable
    return max(candidates, key=lambda item: item[0].version_code)[1] if candidates else None

def render(subjects):
    changes = list(dict.fromkeys(subject.strip() for subject in subjects if subject.strip()))
    bullets = ["- " + subject for subject in changes] or ["- No code changes since the previous release."]
    return "### Changelog\n\n" + "\n".join(bullets) + "\n\n" + INSTALL + "\n"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--ref", default="HEAD")
    args = parser.parse_args()
    tags = git("tag", "--merged", args.ref).splitlines()
    base = previous_tag(args.tag, tags)
    subjects = (git("log", "--no-merges", "--format=%s", "--reverse", f"{base}..{args.ref}", "--").splitlines()
                if base else ["Initial release."])
    print(render(subjects), end="")

if __name__ == "__main__":
    main()