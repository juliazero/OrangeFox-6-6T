"""Make minui updates invalidate the OrangeFox relink step."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"bootable/recovery/prebuilt/Android.mk"
s=p.read_text()
old="LOCAL_REQUIRED_MODULES += $(TARGET_RELINK_LIBRARY_MODULES)\ninclude $(BUILD_PHONY_PACKAGE)"
new="""LOCAL_REQUIRED_MODULES += $(TARGET_RELINK_LIBRARY_MODULES)
# Required modules provide build ordering, not input timestamps.
# Re-run the relink copy whenever the actual minui binary changes.
LOCAL_ADDITIONAL_DEPENDENCIES += $(TARGET_OUT_SHARED_LIBRARIES)/libminuitwrp.so $(RELINK)
include $(BUILD_PHONY_PACKAGE)"""
if new not in s:
    assert s.count(old)==1
    p.write_text(s.replace(old,new,1))
print("OP6XT_MINUI_RELINK_DEP_PASS")
