#include "fpnge.h"

extern "C" size_t gd_png_capacity(size_t width, size_t height) {
    return FPNGEOutputAllocSize(1, 4, width, height, nullptr);
}

#if defined(__AVX2__)
#include <immintrin.h>
#endif

static bool opaque_rgba(const unsigned char *pixels, size_t size) {
    size_t offset = 0;
#if defined(__AVX2__)
    const __m256i alpha_mask = _mm256_set1_epi32(-16777216);
    for (; size - offset >= 32; offset += 32) {
        auto rgba = _mm256_loadu_si256((const __m256i *)(pixels + offset));
        if (!_mm256_testc_si256(rgba, alpha_mask)) {
            return false;
        }
    }
#endif
    for (; size - offset >= 4; offset += 4) {
        if (pixels[offset + 3] != 255) {
            return false;
        }
    }
    return true;
}

// A premultiplied pixel with alpha 255 has the same channel values as an
// unpremultiplied pixel, so such images can be encoded directly.
extern "C" size_t gd_png_encode_raster(
    const void *pixels, size_t width, size_t row_bytes, size_t height,
    void *output, size_t capacity, bool bgra, bool check_alpha) {
    if (check_alpha &&
        (row_bytes != width * 4 || !opaque_rgba((const unsigned char *)pixels, row_bytes * height))) {
        return 0;
    }
    FPNGEOptions options;
    FPNGEFillOptions(&options, 3, FPNGE_CICP_NONE);
    options.channel_order = bgra ? FPNGE_ORDER_BGR : FPNGE_ORDER_RGB;
    return FPNGEEncode(1, 4, pixels, width, row_bytes, height, output, capacity, &options);
}

extern "C" size_t gd_png_encode(const void *pixels, size_t width, size_t row_bytes,
                                size_t height, void *output, size_t capacity) {
    return gd_png_encode_raster(pixels, width, row_bytes, height, output, capacity, false, false);
}
