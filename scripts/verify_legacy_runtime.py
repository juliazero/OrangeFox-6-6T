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

def verify_inventory(d):
    """Check the final packed ramdisk, not intermediate build outputs."""
    import hashlib,re
    names=d['ramdisk-files.txt'][1].decode().splitlines()
    if len(names)!=len(set(names)) or set(names)-{'.'}!=set(d):
        raise ValueError('Ramdisk capture file inventory mismatch')
    checks={}
    for line in d['ramdisk-files.sha256sum'][1].decode().splitlines():
        m=re.fullmatch(r'([0-9a-f]{64})  \./(.+)',line)
        if not m or m[2] in checks:
            raise ValueError('Malformed or duplicate ramdisk checksum entry')
        checks[m[2]]=m[1]
    expected={n for n,(mode,_) in d.items() if stat.S_ISREG(mode)}
    expected-={'ramdisk-files.sha256sum','prop.default'}
    if set(checks)!=expected:
        raise ValueError('Ramdisk checksum inventory mismatch')
    bad=[n for n,h in checks.items() if hashlib.sha256(d[n][1]).hexdigest()!=h]
    if bad:
        raise ValueError('Stale ramdisk checksums: '+', '.join(bad))
    print(f'Final ramdisk checksum verification PASS ({len(checks)} files)')

def verify_shared_installer(images, archive, release):
    """Ensure every recovery and root-manager path ships identical core code."""
    from package_unified import INSTALLER, root_installer_entries, root_dispatch
    here = Path(__file__).parent
    core = (here / "unified-repack.sh").read_bytes()
    codecs=[]
    for kernel, image in images.items():
        d = entries(lzma.decompress(split_image(image)[2], format=lzma.FORMAT_ALONE))
        mode, helper = d["system/bin/op6xt-repack.sh"]
        if not stat.S_ISREG(mode) or not mode & 0o111 or helper != core:
            raise ValueError(f"{kernel}: stale or non-executable shared repacker")
        mode, codec = d["system/bin/op6xt-fast-lzma"]
        if not stat.S_ISREG(mode) or not mode & 0o111 or codec[:4] != b"\x7fELF" or codec[4] != 2 or codec[18:20] != b"\xb7\x00":
            raise ValueError(f"{kernel}: invalid ARM64 fast LZMA compressor")
        codecs.append(codec)
        if "system/bin/op6xt-slot-select" in d:
            raise ValueError(f"{kernel}: obsolete interactive selector")
    if len(set(codecs)) != 1 or archive.namelist().count("op6xt-fast-lzma") != 1 or archive.read("op6xt-fast-lzma") != codecs[0]:
        raise ValueError("Fast LZMA compressor differs between IMG and ZIP")
    if "op6xt-slot-select" in archive.namelist():
        raise ValueError("Obsolete interactive selector in ZIP")
    expected = root_installer_entries(release)
    for name, data in expected.items():
        if archive.namelist().count(name) != 1 or archive.read(name) != data:
            raise ValueError(f"ZIP installer entry differs from source: {name}")
    wrapper = (here / "unified-install-slots.sh").read_text()
    if archive.read(INSTALLER).decode().count(root_dispatch()) != 1:
        raise ValueError("ZIP Android dispatcher differs from shared source")
    if archive.read(INSTALLER).decode().count(wrapper) != 1:
        raise ValueError("ZIP recovery wrapper differs from shared source")
    print("SHARED_INSTALLER_CONSISTENCY_PASS: ZIP, 4.9 IMG, 4.19 IMG, root callbacks")

def verify(image):
    _,_,r=split_image(image);d=entries(lzma.decompress(r,format=lzma.FORMAT_ALONE))
    verify_inventory(d)
    rt=Path(__file__).parent/'legacy-pie/runtime'
    def file(name,executable=False):
        mode,data=d[name]
        if not stat.S_ISREG(mode) or not data or (executable and not mode&0o111):raise ValueError(f'Invalid ramdisk file {name}')
        return data
    for source,target in [('rom-profile.sh','op6xt-rom-profile.sh'),('crypto-dispatch.sh','op6xt-pie-dispatch.sh'),('pie-inner.sh','op6xt-pie-inner.sh'),('stage-pie.sh','op6xt-stage-pie.sh'),('ota-fakepartitions.sh','op6xt-ota-fakepartitions.sh'),('prepdecrypt.sh','prepdecrypt.sh')]:
        assert file('system/bin/'+target,True)==(rt/source).read_bytes(),f'Stale {target}'
    for source,target in [('stage-km3.sh','op6xt-stage-km3.sh'),('km3-inner.sh','op6xt-km3-inner.sh')]:
        assert file('system/bin/'+target,True)==(rt/source).read_bytes(),f'Stale {target}'
    for generation in ('oos8','oos9','oos10','oos11'):
        name='km3-'+generation+'.sha256'
        assert file('system/etc/op6xt-'+name)==(rt/name).read_bytes()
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
    import hashlib
    assert hashlib.sha256(file('system/bin/android.hardware.keymaster@3.0-service-qti',True)).hexdigest()=='abff9bbe80a19b63d1f268abe1e03442ed839b3d4648de9208764c7fc2db04a0'
    assert 'service keymaster-3-0-qti /system/bin/op6xt-pie-dispatch.sh keymaster3' in q.splitlines()
    assert '    start keymaster-3-0-qti' in q.splitlines()
    assert '    stop keymaster-3-0-qti' in f.splitlines()
    assert file('vendor/etc/vintf/manifest.xml')==file('vendor/etc/op6xt-manifest-km4.xml')
    assert b'@3.0::IKeymasterDevice/default' in file('vendor/etc/op6xt-manifest-km3.xml')
    assert b'@4.0::IKeymasterDevice/default' not in file('vendor/etc/op6xt-manifest-km3.xml')
    assert b'on early-init && property:ro.boot.project_name=17819' in file('init.recovery.qcom.rc')
    minui=file('system/lib64/libminuitwrp.so')
    assert b'op6xt_gpu_' not in minui
    assert not any('op6xt-gpu-' in name or 'op6xt-load-stock-gpu' in name or 'op6xt-load-modern-gpu' in name for name in d)
    rec=file('system/bin/recovery',True)
    for needle in (b'OP6xT R: staged legacy LockSettings entry in RAM',b'juliazero',b'OP6xT legacy: KM3 retrieval succeeded'):
        assert needle in rec,needle
    assert b'orangefox.op6xt.pie_rw_test' not in rec
    assert b'restore <backupname-or-path>' in file('system/bin/twrp',True)
    assert b'automatic BLOB upgrade refused' in file('system/bin/keystore2',True)
    ue=file('system/bin/update_engine_sideload',True)
    for needle in (b'/system/bin/op6xt-ota-fakepartitions.sh prepare ',b'/system/bin/op6xt-ota-fakepartitions.sh finish '):
        assert needle in ue,f'Missing OTA lifecycle hook: {needle!r}'
    assert file('system/bin/patchfakepartitions-service.sh',True) == b'#!/system/bin/sh\n# Legacy boot-time fake partitions disabled.\nexit 0\n'
    assert not any(line.strip() == b'start patchfakepartitions-service' for line in file('init.recovery.qcom.rc').splitlines())
    print('Legacy runtime ramdisk verification PASS')
    return r
if __name__=='__main__':
    p=Path(sys.argv[1]);verify(p.read_bytes())
