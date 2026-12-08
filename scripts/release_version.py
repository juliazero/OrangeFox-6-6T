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
    def banner(self):
        return (
            f"OrangeFox Recovery {self.version}",
            "OnePlus 6 / 6T",
            f"Maintained by {AUTHOR}",
            f"Based on OrangeFox {BASE_VERSION}",
        )

if __name__ == "__main__":
    release = Release(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else DEFAULT_VERSION)
    print(release.stem)
