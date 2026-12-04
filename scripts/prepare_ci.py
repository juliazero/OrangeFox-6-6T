"""Disable optional static analysis in test builds, not compiler checks."""
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
patches = [
    (
        "build/soong/cc/tidy.go",
        "func (tidy *tidyFeature) flags(ctx ModuleContext, flags Flags) Flags {",
        "func (tidy *tidyFeature) flags(ctx ModuleContext, flags Flags) Flags {\n\t// Optional CI static analysis.\n\tif ctx.Config().IsEnvTrue(\"ORANGEFOX_CI_SKIP_TIDY\") {\n\t\treturn flags\n\t}",
    ),
    (
        "build/make/core/binary.mk",
        "# my_tidy_checks is empty if clang-tidy is disabled.",
        "ifeq ($(ORANGEFOX_CI_SKIP_TIDY),true)\n  my_tidy_enabled := false\nendif\n\n# my_tidy_checks is empty if clang-tidy is disabled.",
    ),
]
for rel, anchor, replacement in patches:
    path = root / rel
    source = path.read_text()
    if replacement in source:
        continue
    if source.count(anchor) != 1:
        raise SystemExit(f"Upstream changed: {rel}")
    path.write_text(source.replace(anchor, replacement, 1))
    print("Disabled optional analysis:", rel)
