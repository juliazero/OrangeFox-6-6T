"""Install reviewed runtime scripts into a configured unified device checkout.
Graphics is handled by the independent CPU renderer stage.
"""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1]).resolve();device=Path(sys.argv[2]).resolve();rt=Path(__file__).parent/'legacy-pie/runtime'
rr=device/'recovery/root';bindir=rr/'system/bin';etc=rr/'system/etc'
assert bindir.is_dir() and etc.is_dir()
for source,target in [('rom-profile.sh','op6xt-rom-profile.sh'),('crypto-dispatch.sh','op6xt-pie-dispatch.sh'),('pie-inner.sh','op6xt-pie-inner.sh'),('stage-pie.sh','op6xt-stage-pie.sh')]:
 p=bindir/target;shutil.copyfile(rt/source,p);p.chmod(0o755)
shutil.copyfile(rt/'pie.sha256',etc/'op6xt-pie.sha256')
for source,target in [('stage-km3.sh','op6xt-stage-km3.sh'),('km3-inner.sh','op6xt-km3-inner.sh')]:
 p=bindir/target;shutil.copyfile(rt/source,p);p.chmod(0o755)
for generation in ('oos8','oos9','oos10','oos11'):
 name='km3-'+generation+'.sha256'
 shutil.copyfile(rt/name,etc/('op6xt-'+name))
qcom=root/'device/qcom/twrp-common'
shutil.copyfile(rt/'prepdecrypt.sh',qcom/'crypto/system/bin/prepdecrypt.sh')
def patch(path,changes):
 s=path.read_text()
 for a,b in changes:
  if b in s:continue
  if s.count(a)!=1:raise SystemExit(f'Unexpected init source {path}: {a}')
  s=s.replace(a,b,1)
 path.write_text(s,encoding='utf-8',newline='\n')
# Preserve upstream non-QTI services and version triggers. Require prepdecrypt
# to finish before starting services that rely on the installed SPL.
q=qcom/'crypto/init.recovery.qcom_decrypt.rc'
changes=[('service qseecomd /system/bin/qseecomd\n','service qseecomd /system/bin/op6xt-pie-dispatch.sh qseecomd\n'),('service keymaster-4-0-qti /system/bin/android.hardware.keymaster@4.0-service-qti\n','service keymaster-4-0-qti /system/bin/op6xt-pie-dispatch.sh keymaster4\n')]
for line in q.read_text().splitlines():
 if line.startswith('on property:') and '.listeners.registered=true' in line and 'property:crypto.ready=1' not in line:changes.append((line+'\n',line+' && property:crypto.ready=1\n'))
changes.append(('service keymaster-3-0-qti /system/bin/android.hardware.keymaster@3.0-service-qti\n','service keymaster-3-0-qti /system/bin/op6xt-pie-dispatch.sh keymaster3\n'))
patch(q,changes)
f=qcom/'crypto_fbe/init.recovery.qcom_decrypt.fbe.rc'
patch(f,[('service gatekeeper-1-0-qti /system/bin/android.hardware.gatekeeper@1.0-service-qti\n','service gatekeeper-1-0-qti /system/bin/op6xt-pie-dispatch.sh gatekeeper\n'),('on property:vendor.sys.listeners.registered=true\n','on property:vendor.sys.listeners.registered=true && property:crypto.ready=1\n')])
# The Qualcomm phony packages run copy commands only on their install edge.
# Declare the actual source inputs so incremental builds cannot keep stale files.
mk=qcom/'Android.mk'
patch(mk,[
 ('    LOCAL_MODULE := qcom_decrypt_fbe\n',
  '    LOCAL_MODULE := qcom_decrypt_fbe\n    LOCAL_ADDITIONAL_DEPENDENCIES += $(LOCAL_PATH)/crypto_fbe/init.recovery.qcom_decrypt.fbe.rc $(LOCAL_PATH)/scripts/service_cleanup.bash\n'),
 ('    LOCAL_MODULE := qcom_decrypt\n',
  '    LOCAL_MODULE := qcom_decrypt\n    LOCAL_ADDITIONAL_DEPENDENCIES += $(LOCAL_PATH)/crypto/init.recovery.qcom_decrypt.rc $(LOCAL_PATH)/crypto/system/bin/prepdecrypt.sh $(LOCAL_PATH)/scripts/service_cleanup.bash\n')])
# service_cleanup compares executable basenames. A dispatcher must be
# recognized as the underlying HAL, otherwise it removes all KM triggers.
cleanup=qcom/'scripts/service_cleanup.bash'
old_cleanup=cleanup.read_text()
old_mapping="s/^op6xt-pie-dispatch.sh keymaster4$/android.hardware.keymaster@4.0-service-qti/"
new_mapping=old_mapping+";s/^op6xt-pie-dispatch.sh keymaster3$/android.hardware.keymaster@3.0-service-qti/"
if old_mapping in old_cleanup and new_mapping not in old_cleanup:
 cleanup.write_text(old_cleanup.replace(old_mapping,new_mapping,1),newline="\n")
patch(cleanup,[
 ('''rc_service_paths=($(grep '^service.*keymaster' "$decrypt_rc" | awk -F'/' '{print $NF}'))''',
  '''rc_service_paths=($(grep '^service.*keymaster' "$decrypt_rc" | awk -F'/' '{print $NF}' | sed 's/^op6xt-pie-dispatch.sh keymaster4$/android.hardware.keymaster@4.0-service-qti/;s/^op6xt-pie-dispatch.sh keymaster3$/android.hardware.keymaster@3.0-service-qti/'))'''),
 ('''rc_service_paths+=($(grep '^service.*gatekeeper' "$decrypt_fbe_rc" | awk -F'/' '{print $NF}'))''',
  '''rc_service_paths+=($(grep '^service.*gatekeeper' "$decrypt_fbe_rc" | awk -F'/' '{print $NF}' | sed 's/^op6xt-pie-dispatch.sh gatekeeper$/android.hardware.gatekeeper@1.0-service-qti/'))''')])
for name in ('android.hardware.keymaster@3.0-service-qti','android.hardware.keymaster@4.0-service-qti','android.hardware.gatekeeper@1.0-service-qti','qseecomd'):
 if not (bindir/name).is_file():raise SystemExit(f'Missing required dispatcher target: {name}')
# A changed executable must invalidate the relink phony package, not just
# build the system copy. Keystore2 contains the legacy key-upgrade guard.
prebuilt=root/'bootable/recovery/prebuilt/Android.mk'
# These compiled shared libraries are copied by a phony install edge.
# Required modules alone are order dependencies, not rebuild dependencies.
patch(prebuilt,[('LOCAL_MODULE := relink_libraries\n',
 'LOCAL_MODULE := relink_libraries\nLOCAL_ADDITIONAL_DEPENDENCIES += $(TARGET_OUT_SHARED_LIBRARIES)/libminuitwrp.so $(TARGET_OUT_SHARED_LIBRARIES)/libtar.so $(TARGET_OUT_SHARED_LIBRARIES)/libfs_mgr.so $(TARGET_OUT_SHARED_LIBRARIES)/libbootloader_message.so\n')])
patch(prebuilt,[('LOCAL_MODULE := relink_binaries\n',
 'LOCAL_MODULE := relink_binaries\nLOCAL_ADDITIONAL_DEPENDENCIES += $(TARGET_OUT_EXECUTABLES)/keystore2\n')])
print('Legacy runtime installed:',rr)
