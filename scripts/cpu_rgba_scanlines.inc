// ARM64 fast scanlines for the exact non-premultiplied 32-bit minui pipeline.
#if defined(__aarch64__)
#include <arm_neon.h>

static inline uint8x8_t op6xt_mix8(uint8x8_t s, uint8x8_t d,
                                   uint16x8_t a, uint16x8_t inv) {
    return vshrn_n_u16(vmlaq_u16(vmulq_u16(vmovl_u8(s), a), vmovl_u8(d), inv), 8);
}

enum class Op6xtSource { Solid, Mask, RGBA, BGRA };
template<Op6xtSource Mode>
static void scanline_op6xt_rgba(context_t* c) {
    const int x = c->iterators.xl, y = c->iterators.y;
    int count = c->iterators.xr - x;
    const auto& cb = c->state.buffers.color;
    const auto& tx = c->state.texture[0];
    const uint32_t color = GGL_HOST_TO_RGBA(c->packed);
    uint8_t* d = cb.data + (size_t(y)*cb.stride+x)*4;
    const uint8_t* s = nullptr;
    if (Mode != Op6xtSource::Solid) {
        const int u = (tx.shade.is0 >> 16)+x, v = (tx.shade.it0 >> 16)+y;
        // Keep the original bounds contract, but avoid reading outside a texture.
        if (u < 0 || v < 0 || v >= int(tx.surface.height) ||
            count > int(tx.surface.width)-u) return;
        s = tx.surface.data+(size_t(v)*tx.surface.stride+u)*
            (Mode == Op6xtSource::Mask ? 1 : 4);
    }
    const bool bgra = cb.format == GGL_PIXEL_FORMAT_BGRA_8888;
    uint8x8x4_t constant;
    for (int k=0;k<4;k++) constant.val[k]=vdup_n_u8(uint8_t(color>>(k*8)));
    while (count >= 8) {
        uint8x8x4_t pix = constant;
        if (Mode == Op6xtSource::Mask) { pix.val[3]=vld1_u8(s); s+=8; }
        if (Mode == Op6xtSource::RGBA || Mode == Op6xtSource::BGRA) {
            pix=vld4_u8(s);s+=32;
            if (bgra != (Mode==Op6xtSource::BGRA)) {
                auto t=pix.val[0];pix.val[0]=pix.val[2];pix.val[2]=t;
            }
        }
        auto a=vmovl_u8(pix.val[3]);
        a=vaddq_u16(a,vshrq_n_u16(a,7));
        const auto inv=vsubq_u16(vdupq_n_u16(256),a);
        const auto old=vld4_u8(d);
        for (int k=0;k<3;k++) pix.val[k]=op6xt_mix8(pix.val[k],old.val[k],a,inv);
        // Match PixelFlinger JIT: alpha is also expanded to 0..256 before blending.
        pix.val[3]=vshrn_n_u16(vmlaq_u16(vmulq_u16(a,a),vmovl_u8(old.val[3]),inv),8);
        vst4_u8(d,pix);d+=32;count-=8;
    }
    while (count-->0) {
        uint8_t pix[4]={uint8_t(color),uint8_t(color>>8),uint8_t(color>>16),uint8_t(color>>24)};
        if (Mode==Op6xtSource::Mask) pix[3]=*s++;
        if (Mode==Op6xtSource::RGBA || Mode==Op6xtSource::BGRA) {
            memcpy(pix,s,4);s+=4;
            if (bgra!=(Mode==Op6xtSource::BGRA)) {
                uint8_t t=pix[0];pix[0]=pix[2];pix[2]=t;
            }
        }
        unsigned a=pix[3]+(pix[3]>>7);
        for(int k=0;k<3;k++) d[k]=(pix[k]*a+d[k]*(256-a))>>8;
        d[3]=uint8_t((a*a+d[3]*(256-a))>>8);
        d+=4;
    }
}
#endif
