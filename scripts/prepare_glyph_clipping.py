"""Prevent glyph pixels from wrapping across text bitmap rows."""
from pathlib import Path
import sys
import hashlib,json
p=Path(sys.argv[1])/"bootable/recovery/minuitwrp/truetype.cpp"
s=p.read_text()
a=s.index("int twrpTruetype::gr_ttf_copy_glyph_to_surface(")
b=s.index("\nvoid twrpTruetype::gr_ttf_calcMaxFontHeight",a)
new=r'''int twrpTruetype::gr_ttf_copy_glyph_to_surface(GGLSurface *dest, FT_BitmapGlyph glyph, int offX, int offY, int base) {
    if (!dest || !glyph || !dest->data || dest->width <= 0 ||
        dest->height <= 0 || dest->stride < dest->width)
        return -1;

    const auto& bitmap = glyph->bitmap;
    if (bitmap.pixel_mode != FT_PIXEL_MODE_GRAY) {
        fprintf(stderr, "Unsupported pixel mode in FT_BitmapGlyph %d\n", bitmap.pixel_mode);
        return -1;
    }
    if (!bitmap.width || !bitmap.rows) return 0;
    if (!bitmap.buffer) return -1;

    // Clip each glyph to the logical text bitmap, including negative bearings.
    // In particular, a leading 'j' must not wrap into the previous row.
    const int64_t x = int64_t(offX) + glyph->left;
    const int64_t y = int64_t(offY) + base - glyph->top;
    const int64_t left = x < 0 ? -x : 0;
    const int64_t top = y < 0 ? -y : 0;
    const int64_t right = int64_t(bitmap.width) < int64_t(dest->width) - x
                            ? int64_t(bitmap.width) : int64_t(dest->width) - x;
    const int64_t bottom = int64_t(bitmap.rows) < int64_t(dest->height) - y
                            ? int64_t(bitmap.rows) : int64_t(dest->height) - y;
    if (left >= right || top >= bottom) return 0;
    for (int64_t row = top; row < bottom; ++row) {
        const auto* src = bitmap.buffer + row * int64_t(bitmap.pitch) + left;
        auto* dst = dest->data + (y + row) * int64_t(dest->stride) + x + left;
        // Preserve neighbouring glyph coverage in case their bearings overlap.
        for (int64_t col = 0; col < right - left; ++col)
            if (src[col] > dst[col]) dst[col] = src[col];
    }
    return 0;
}
'''
marker=Path(sys.argv[1])/"bootable/recovery/.op6xt-legacy-pie-stage.json"
state=json.loads(marker.read_text()) if marker.exists() else None
rel="bootable/recovery/minuitwrp/truetype.cpp"
sha=lambda text: hashlib.sha256(text.encode()).hexdigest()
if state is not None and rel in state:
    assert sha(s)==state[rel], f"Staged source changed: {rel}"
if s[a:b]!=new:
    assert "FIXME: if glyph->left is negative" in s[a:b]
    updated=s[:a]+new+s[b:]
    p.write_text(updated)
    if state is not None and rel in state:
        state[rel]=sha(updated)
        marker.write_text(json.dumps(state,indent=2)+"\n")
print("V127_GLYPH_CLIP_STAGE_PASS")