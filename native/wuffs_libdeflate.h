/* Included inside the pinned Wuffs amalgamation by prepare_wuffs_libdeflate.py. */
#include <libdeflate.h>
#include <pthread.h>

struct gd_inflate_state {
    struct libdeflate_decompressor *decoder;
    uint8_t *compressed;
    size_t capacity;
};

static pthread_key_t gd_inflate_key;
static pthread_once_t gd_inflate_once = PTHREAD_ONCE_INIT;
static bool gd_inflate_key_ready;

static void gd_free_inflate_state(void *ptr) {
    struct gd_inflate_state *state = ptr;
    if (state->decoder) {
        libdeflate_free_decompressor(state->decoder);
    }
    free(state->compressed);
    free(state);
}

static void gd_create_inflate_key(void) {
    gd_inflate_key_ready = pthread_key_create(&gd_inflate_key, gd_free_inflate_state) == 0;
}

static struct gd_inflate_state *gd_get_inflate_state(void) {
    if (pthread_once(&gd_inflate_once, gd_create_inflate_key) || !gd_inflate_key_ready) {
        return NULL;
    }
    struct gd_inflate_state *state = pthread_getspecific(gd_inflate_key);
    if (!state) {
        state = calloc(1, sizeof(*state));
        if (!state) {
            return NULL;
        }
        state->decoder = libdeflate_alloc_decompressor();
        if (!state->decoder || pthread_setspecific(gd_inflate_key, state)) {
            gd_free_inflate_state(state);
            return NULL;
        }
    }
    return state;
}

static size_t gd_idat_length(const uint8_t *chunk) {
    return wuffs_base__peek_u32be__no_bounds_check(chunk);
}

static bool gd_inflate_idat(wuffs_png__decoder *self, wuffs_base__io_buffer *src,
                            wuffs_base__slice_u8 work) {
    size_t expected = self->private_impl.f_pass_workbuf_length;
    if (!src || !src->meta.closed || self->private_impl.f_interlace_pass ||
        self->private_impl.f_chunk_type_array[0] != 'I' || self->private_impl.f_workbuf_wi ||
        !expected || expected > work.len || src->meta.ri < 8) {
        return false;
    }

    const uint8_t *begin = src->data.ptr + src->meta.ri - 8;
    const uint8_t *limit = src->data.ptr + src->meta.wi;
    const uint8_t *end = begin;
    size_t compressed_size = 0;
    // IDAT chunks form one zlib stream. Verify each PNG chunk CRC before
    // passing its payload to libdeflate, which checks the zlib checksum.
    while ((size_t)(limit - end) >= 12 && memcmp(end + 4, "IDAT", 4) == 0) {
        size_t len = gd_idat_length(end);
        if (len > (size_t)(limit - end) - 12 ||
            libdeflate_crc32(0, end + 4, len + 4) !=
                wuffs_base__peek_u32be__no_bounds_check(end + 8 + len)) {
            return false;
        }
        compressed_size += len;
        end += len + 12;
    }
    if (!compressed_size) {
        return false;
    }

    struct gd_inflate_state *state = gd_get_inflate_state();
    if (!state) {
        return false;
    }
    const uint8_t *input = begin + 8;
    if (end != begin + gd_idat_length(begin) + 12) {
        if (state->capacity < compressed_size) {
            uint8_t *next = realloc(state->compressed, compressed_size);
            if (!next) {
                return false;
            }
            state->compressed = next;
            state->capacity = compressed_size;
        }
        size_t written = 0;
        for (const uint8_t *chunk = begin; chunk < end;) {
            size_t len = gd_idat_length(chunk);
            memcpy(state->compressed + written, chunk + 8, len);
            written += len;
            chunk += len + 12;
        }
        input = state->compressed;
    }

    size_t consumed = 0;
    // A NULL output count requires exactly the number of bytes in the PNG pass.
    if (libdeflate_zlib_decompress_ex(state->decoder, input, compressed_size,
                                    work.ptr, expected, &consumed, NULL) != LIBDEFLATE_SUCCESS ||
        consumed != compressed_size) {
        return false;
    }
    src->meta.ri = (size_t)(end - src->data.ptr);
    self->private_impl.f_workbuf_wi = expected;
    self->private_impl.f_chunk_length = 0;
    return true;
}

static wuffs_base__status gd_decode_pass(wuffs_png__decoder *self,
    wuffs_base__io_buffer *src, wuffs_base__slice_u8 work) {
    if (gd_inflate_idat(self, src, work)) {
        return wuffs_base__make_status(NULL);
    }
    return wuffs_png__decoder__decode_pass(self, src, work);
}
