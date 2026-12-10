"""Keep generated theme pixels in the same channel order as decoded PNGs."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"bootable/recovery"
changes={}
def edit(rel,old,new,count=1):
    p=root/rel
    s=changes.get(p,p.read_text())
    if s.count(new)==count:
        return
    if s.count(old)!=count:
        raise SystemExit(f"Unexpected theme color source: {rel}: {old[:80]}")
    changes[p]=s.replace(old,new)
edit("minuitwrp/resources.cpp","int res_get_pixel_format(void) {",'''// OP6xT: use the same byte order as the PNG/JPEG loaders.
extern "C" bool res_uses_bgr_order(void) {
#if defined(RECOVERY_ARGB) || defined(RECOVERY_BGRA) || defined(RECOVERY_ABGR)
    return true;
#else
    return false;
#endif
}

int res_get_pixel_format(void) {''')
edit("gui/nanosvg.hpp",'int res_create_svg_surface(const char* name, float scale, gr_surface* pSurface);','''#include <stdint.h>

// GUI is built separately from minuitwrp and does not inherit its pixel flags.
extern "C" bool res_uses_bgr_order(void);

static inline uint32_t theme_swap_rb(uint32_t pixel) {
    return (pixel & 0xFF00FF00u) | ((pixel & 0xFFu) << 16) |
           ((pixel >> 16) & 0xFFu);
}

static inline uint32_t theme_pack_rgba(unsigned char r, unsigned char g,
                                       unsigned char b, unsigned char a) {
    const uint32_t rgba = (uint32_t(a) << 24) | (uint32_t(b) << 16) |
                          (uint32_t(g) << 8) | uint32_t(r);
    return res_uses_bgr_order() ? theme_swap_rb(rgba) : rgba;
}

static inline void theme_convert_rgba(uint32_t* pixels, size_t count) {
    if (res_uses_bgr_order()) {
        for (size_t i = 0; i < count; ++i)
            pixels[i] = theme_swap_rb(pixels[i]);
    }
}

int res_create_svg_surface(const char* name, float scale, gr_surface* pSurface);''')
edit("gui/nanosvg.cpp","\tnsvgRasterize(rast, image, 0, 0, scale, (unsigned char*)img, w, h, w*4);",'''\tnsvgRasterize(rast, image, 0, 0, scale, (unsigned char*)img, w, h, w*4);
\t// NanoSVG always emits RGBA, unlike minuitwrp's native PNG decoder.
\ttheme_convert_rgba(img, size_t(w) * size_t(h));''')
edit("gui/resources.cpp","const uint32_t tint_rgb = (color.blue << 16) | (color.green << 8) | color.red;","const uint32_t tint_rgb = theme_pack_rgba(color.red, color.green, color.blue, 0);")
edit("gui/resources.cpp","const uint32_t px = (color.alpha << 24) | (color.blue << 16) | (color.green << 8) | color.red;","const uint32_t px = theme_pack_rgba(color.red, color.green, color.blue, color.alpha);")
edit("gui/resources.cpp","const uint32_t px_aa = ((color.alpha / 2) << 24) | (color.blue << 16) | (color.green << 8) | color.red;","const uint32_t px_aa = theme_pack_rgba(color.red, color.green, color.blue, color.alpha / 2);",2)
for p,s in changes.items():
    p.write_text(s)
print("THEME_COLOR_ORDER_PASS",len(changes),"changed files")