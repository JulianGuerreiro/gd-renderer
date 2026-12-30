#define WUFFS_IMPLEMENTATION
#define WUFFS_CONFIG__MODULES
#define WUFFS_CONFIG__MODULE__BASE
#define WUFFS_CONFIG__MODULE__ADLER32
#define WUFFS_CONFIG__MODULE__CRC32
#define WUFFS_CONFIG__MODULE__DEFLATE
#define WUFFS_CONFIG__MODULE__ZLIB
#define WUFFS_CONFIG__MODULE__PNG
#include "wuffs-v0.3.c"
#if defined(__AVX2__)
#include <immintrin.h>
#endif

static void premultiply(uint8_t *pixels, size_t size) {
    size_t offset = 0;
#if defined(__AVX2__)
    // Both channel orders store alpha in the fourth byte of each pixel.
    const __m256i alpha_shuffle = _mm256_setr_epi8(
        3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15,
        3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15);
    const __m256i alpha_mask = _mm256_set1_epi32(-16777216);
    const __m256i bias = _mm256_set1_epi16(128);
    const __m256i zero = _mm256_setzero_si256();
    for (; size - offset >= 32; offset += 32) {
        __m256i rgba = _mm256_loadu_si256((const __m256i *)(pixels + offset));
        __m256i alpha = _mm256_shuffle_epi8(rgba, alpha_shuffle);
        __m256i low = _mm256_mullo_epi16(
            _mm256_unpacklo_epi8(rgba, zero), _mm256_unpacklo_epi8(alpha, zero));
        __m256i high = _mm256_mullo_epi16(
            _mm256_unpackhi_epi8(rgba, zero), _mm256_unpackhi_epi8(alpha, zero));
        // Match Skia's rounded division by 255 on each color channel.
        low = _mm256_add_epi16(low, bias);
        high = _mm256_add_epi16(high, bias);
        low = _mm256_srli_epi16(_mm256_add_epi16(low, _mm256_srli_epi16(low, 8)), 8);
        high = _mm256_srli_epi16(_mm256_add_epi16(high, _mm256_srli_epi16(high, 8)), 8);
        __m256i premul = _mm256_packus_epi16(low, high);
        premul = _mm256_blendv_epi8(premul, rgba, alpha_mask);
        _mm256_storeu_si256((__m256i *)(pixels + offset), premul);
    }
#endif
    for (; size - offset >= 4; offset += 4) {
        unsigned alpha = pixels[offset + 3];
        for (size_t channel = 0; channel < 3; channel++) {
            unsigned product = pixels[offset + channel] * alpha + 128;
            pixels[offset + channel] = (product + (product >> 8)) >> 8;
        }
    }
}

static bool supported_png(const uint8_t *input, size_t size) {
    if (size < 33 || input[24] == 16) {
        return false;
    }
    // Leave animated PNGs and malformed chunk framing to Skia.
    for (size_t pos = 8; size - pos >= 12;) {
        const uint8_t *chunk = input + pos;
        uint32_t length = wuffs_base__peek_u32be__no_bounds_check(chunk);
        if (length > size - pos - 12 || memcmp(chunk + 4, "acTL", 4) == 0) {
            return false;
        }
        if (memcmp(chunk + 4, "IEND", 4) == 0) {
            return length == 0;
        }
        pos += (size_t)length + 12;
    }
    return false;
}

bool gd_decode_png(uint8_t *input, size_t size, uint8_t *output, size_t output_size,
                   uint32_t width, uint32_t height, bool bgra, bool gray) {
    if (!supported_png(input, size)) {
        return false;
    }
    wuffs_png__decoder decoder;
    wuffs_base__status status = wuffs_png__decoder__initialize(
        &decoder, sizeof(decoder), WUFFS_VERSION,
        WUFFS_INITIALIZE__LEAVE_INTERNAL_BUFFERS_UNINITIALIZED);
    if (!wuffs_base__status__is_ok(&status)) {
        return false;
    }

    wuffs_base__io_buffer src = wuffs_base__ptr_u8__reader(input, size, true);
    wuffs_base__image_config config = {0};
    status = wuffs_png__decoder__decode_image_config(&decoder, &config, &src);
    if (!wuffs_base__status__is_ok(&status) ||
        wuffs_base__pixel_config__width(&config.pixcfg) != width ||
        wuffs_base__pixel_config__height(&config.pixcfg) != height) {
        return false;
    }

    bool opaque = wuffs_base__image_config__first_frame_is_opaque(&config);
    uint32_t format = gray ? WUFFS_BASE__PIXEL_FORMAT__Y :
        (bgra ? WUFFS_BASE__PIXEL_FORMAT__BGRA_NONPREMUL :
                WUFFS_BASE__PIXEL_FORMAT__RGBA_NONPREMUL);
    wuffs_base__pixel_config__set(
        &config.pixcfg, format, WUFFS_BASE__PIXEL_SUBSAMPLING__NONE, width, height);
    wuffs_base__pixel_buffer dst = {0};
    status = wuffs_base__pixel_buffer__set_from_slice(
        &dst, &config.pixcfg, wuffs_base__make_slice_u8(output, output_size));
    if (!wuffs_base__status__is_ok(&status)) {
        return false;
    }

    uint64_t work_size = wuffs_png__decoder__workbuf_len(&decoder).max_incl;
    if (work_size > SIZE_MAX) {
        return false;
    }
    uint8_t *work = malloc(work_size ? (size_t)work_size : 1);
    if (!work) {
        return false;
    }
    status = wuffs_png__decoder__decode_frame(
        &decoder, &dst, &src, WUFFS_BASE__PIXEL_BLEND__SRC,
        wuffs_base__make_slice_u8(work, (size_t)work_size), NULL);
    free(work);
    if (!wuffs_base__status__is_ok(&status)) {
        return false;
    }

    if (!gray && !opaque) {
        premultiply(output, output_size);
    }
    return true;
}
