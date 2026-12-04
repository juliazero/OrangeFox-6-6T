from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/'bootable/recovery/libpixelflinger/scanline.cpp'
s=p.read_text()
tag='// ARM64 fast scanlines for the exact non-premultiplied 32-bit minui pipeline.'
if tag not in s:
    anchor='#include <string.h>'
    assert s.count(anchor)==1
    s=s.replace(anchor,anchor+'\n#if defined(__aarch64__)\n#include <arm_neon.h>\n#endif',1)
    anchor='static void pick_scanline(context_t* c)\n{'
    assert s.count(anchor)==1
    code=Path(__file__).with_name('cpu_rgba_scanlines.inc').read_text().replace('#include <arm_neon.h>\n','')
    select=r'''#if defined(__aarch64__)
    // Match all relevant pipeline state, not just the texture format.
    const uint32_t fmt=GGL_READ_NEEDS(CB_FORMAT,c->state.needs.n);
    if (fmt==GGL_PIXEL_FORMAT_RGBA_8888 || fmt==GGL_PIXEL_FORMAT_BGRA_8888) {
        for (uint32_t tex : {0u, uint32_t(GGL_PIXEL_FORMAT_A_8),
                             uint32_t(GGL_PIXEL_FORMAT_RGBA_8888),
                             uint32_t(GGL_PIXEL_FORMAT_BGRA_8888)}) {
            const needs_filter_t f={
                {0x03545400u|fmt,0x00000077,{tex ? (0x00000A00u|tex) : 0u,0}},
                {0xFFFFFFFF,0xFFFFFFFF,{0xFFFFFFFF,0x0000003F}}
            };
            if (!c->state.needs.match(f)) continue;
            c->init_y=init_y_packed;
            switch(tex) {
                case 0: c->scanline=scanline_op6xt_rgba<Op6xtSource::Solid>; break;
                case GGL_PIXEL_FORMAT_A_8: c->scanline=scanline_op6xt_rgba<Op6xtSource::Mask>; break;
                case GGL_PIXEL_FORMAT_RGBA_8888: c->scanline=scanline_op6xt_rgba<Op6xtSource::RGBA>; break;
                case GGL_PIXEL_FORMAT_BGRA_8888: c->scanline=scanline_op6xt_rgba<Op6xtSource::BGRA>; break;
            }
            return;
        }
    }
#endif
'''
    s=s.replace(anchor,code+'\n'+anchor+'\n'+select,1)
    p.write_text(s)
    print('ARM64 RGBA scanlines staged')
else:
    a=s.index(tag)
    b=s.index('static void pick_scanline(context_t* c)',a)
    code=Path(__file__).with_name('cpu_rgba_scanlines.inc').read_text().replace('#include <arm_neon.h>\n','')
    n=s[:a]+code+'\n'+s[b:]
    if n!=s:p.write_text(n)
    print('ARM64 RGBA scanlines already staged')
