"""Fail closed if a legacy runtime build contains stale or missing ramdisk components."""
from pathlib import Path
import lzma,stat,sys
from package_unified import split_image

def entries(raw):
    p=0;result={}
    while p+110<=len(raw):
        if raw[p:p+6]!=b'070701':raise ValueError('Invalid newc header')
        f=[int(raw[p+6+i*8:p+14+i*8],16) for i in range(13)]
        name=raw[p+110:p+110+f[11]-1].decode();at=(p+110+f[11]+3)&~3;p=(at+f[6]+3)&~3
        if name=='TRAILER!!!':
            if any(raw[p:]):raise ValueError('Unexpected trailing data')
            return result
        if name in result:raise ValueError(f'Duplicate ramdisk entry {name}')
        result[name]=(f[1],raw[at:at+f[6]])
    raise ValueError('Missing CPIO trailer')

def verify(image):
    _,_,r=split_image(image);d=entries(lzma.decompress(r,format=lzma.FORMAT_ALONE))
    rt=Path(__file__).parent/'legacy-pie/runtime'
    def file(name,executable=False):
        mode,data=d[name]
        if not stat.S_ISREG(mode) or not data or (executable and not mode&0o111):raise ValueError(f'Invalid ramdisk file {name}')
        return data
    for source,target in [('rom-profile.sh','op6xt-rom-profile.sh'),('crypto-dispatch.sh','op6xt-pie-dispatch.sh'),('pie-inner.sh','op6xt-pie-inner.sh'),('stage-pie.sh','op6xt-stage-pie.sh'),('ota-fakepartitions.sh','op6xt-ota-fakepartitions.sh'),('prepdecrypt.sh','prepdecrypt.sh')]:
        assert file('system/bin/'+target,True)==(rt/source).read_bytes(),f'Stale {target}'
    # Verify both shared installers and runtime helpers were actually copied.
    for source,target in [('unified-fstab.sh','op6xt-fstab.sh'),('unified-repack.sh','op6xt-repack.sh'),
                          ('unified-ota-fbe-check.sh','op6xt-ota-fbe-check.sh'),('unified-fbe-common.sh','op6xt-fbe-common.sh')]:
        assert file('system/bin/'+target,True)==(rt.parent.parent/source).read_bytes(),f'Stale {target}'
    assert b'--version-only' in file('system/bin/fscryptpolicyget',True)
    assert file('system/etc/op6xt-pie.sha256')==(rt/'pie.sha256').read_bytes()
    q=file('init.recovery.qcom_decrypt.rc').decode();f=file('init.recovery.qcom_decrypt.fbe.rc').decode()
    for line,content in [('service qseecomd /system/bin/op6xt-pie-dispatch.sh qseecomd',q),('service keymaster-4-0-qti /system/bin/op6xt-pie-dispatch.sh keymaster4',q),('service gatekeeper-1-0-qti /system/bin/op6xt-pie-dispatch.sh gatekeeper',f),('    start keymaster-4-0-qti',q),('    start gatekeeper-1-0-qti',f)]:
        assert line in content.splitlines(),f'Missing HAL service/trigger: {line}'
    for n in ('qseecomd','android.hardware.keymaster@4.0-service-qti','android.hardware.gatekeeper@1.0-service-qti'):
        file('system/bin/'+n,True)
    minui=file('system/lib64/libminuitwrp.so')
    assert b'op6xt_gpu_' not in minui
    assert not any('op6xt-gpu-' in name or 'op6xt-load-stock-gpu' in name or 'op6xt-load-modern-gpu' in name for name in d)
    rec=file('system/bin/recovery',True)
    for needle in (b'OP6xT R: staged legacy LockSettings entry in RAM',b'juliazero'):
        assert needle in rec,needle
    assert b'orangefox.op6xt.pie_rw_test' not in rec
    assert b'restore <backupname-or-path>' in file('system/bin/twrp',True)
    assert b'automatic BLOB upgrade refused' in file('system/bin/keystore2',True)
    ue=file('system/bin/update_engine_sideload',True)
    for needle in (b'/system/bin/op6xt-ota-fakepartitions.sh prepare ',b'/system/bin/op6xt-ota-fakepartitions.sh finish '):
        assert needle in ue,f'Missing OTA lifecycle hook: {needle!r}'
    assert b'[ "$(getprop ro.boot.project_name)" != 18801 ] || exit 0' in file('system/bin/patchfakepartitions-service.sh',True)
    print('Legacy runtime ramdisk verification PASS')
    return r
if __name__=='__main__':
    p=Path(sys.argv[1]);verify(p.read_bytes())
