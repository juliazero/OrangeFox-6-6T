"""Shared release identity and asset names for local builds and CI."""
import re
import sys
from dataclasses import dataclass

BASE_VERSION = "R12.0"
DEFAULT_VERSION = "1.0.0"
AUTHOR = "juliazero"

@dataclass(frozen=True)
class Release:
    version: str = DEFAULT_VERSION

    def __post_init__(self):
        match = re.fullmatch(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]?)\.(0|[1-9][0-9]?)(?:-(alpha|beta|rc)\.([1-9]|[12][0-9]))?", self.version)
        if not match or self.version_code > 2147483647:
            raise ValueError(f"Invalid release version: {self.version}. Use X.Y.Z or X.Y.Z-alpha/beta/rc.N (N=1..29).")

    @property
    def version_code(self):
        core, _, pre = self.version.partition("-")
        major, minor, patch = map(int, core.split("."))
        rank = 99
        if pre:
            kind, number = pre.split(".")
            rank = {"alpha": 0, "beta": 30, "rc": 60}[kind] + int(number)
        return major * 1000000 + minor * 10000 + patch * 100 + rank

    @property
    def stem(self):
        return f"OrangeFox-{BASE_VERSION}-v{self.version}-OP6xT"

    @property
    def zip_name(self):
        return self.stem + ".zip"

    def image_name(self, kernel):
        if kernel not in ("4.9", "4.19"):
            raise ValueError("Unsupported kernel")
        return f"{self.stem}-{kernel}.img"

    @property
    def assets(self):
        return (self.zip_name, self.image_name("4.9"), self.image_name("4.19"))

    @property
    def manager_name(self):
        return f"OrangeFox {BASE_VERSION} Installer v{self.version}"

    @property
    def manager_author(self):
        return f"{AUTHOR} for OnePlus 6 / 6T"

    @property
    def banner(self):
        # Match the native two-line root-manager header.
        lines = (self.manager_name, f"by {self.manager_author}")
        border = "*" * (max(map(len, lines)) + 2)
        return (border, *lines, border)

def next_version(mode, manual, existing):
    """Use numeric SemVer order, including reserved release tags."""
    if mode == "manual":
        if not manual:
            raise ValueError("Enter a manual version without the leading v.")
        return Release(manual).version
    if mode not in ("patch", "minor", "major"):
        raise ValueError(f"Unknown version mode: {mode}")

    stable = []
    preview = []
    for tag in existing:
        if not tag.startswith("v"):
            continue
        try:
            version = Release(tag[1:]).version
        except ValueError:
            continue
        core = tuple(map(int, version.partition("-")[0].split(".")))
        (preview if "-" in version else stable).append(core)

    # Until the first stable release, promote the highest preview core
    # (or the default local version) when patch is selected.
    base = max(stable) if stable else max(preview, default=tuple(map(int, DEFAULT_VERSION.split("."))))
    major, minor, patch = base
    if mode == "major":
        result = (major + 1, 0, 0)
    elif mode == "minor":
        result = (major, minor + 1, 0)
    elif stable:
        result = (major, minor, patch + 1)
    else:
        result = base
    return Release(".".join(map(str, result))).version


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--next":
        print(next_version(sys.argv[2], sys.argv[3], sys.stdin.read().splitlines()))
    else:
        release = Release(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else DEFAULT_VERSION)
        print(release.stem)
