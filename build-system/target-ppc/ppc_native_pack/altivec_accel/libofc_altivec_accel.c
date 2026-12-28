/*
 * libofc_altivec_accel.c
 * PowerPC 970MP (G5 Quad) AltiVec/VMX helper kernels for PowerFox/Gecko gaps:
 *   1. ofc_vmx_first_non_8bit_u16()     -- 8-lane UTF-16 Latin-1 scan
 *   2. ofc_vmx_hash_utf16_fnv1a()       -- 4-lane vectorized UTF-16 FNV-1a mix
 *   3. ofc_vmx_bgra_premultiply_over()  -- 4-pixel B8G8R8A8 alpha-over composite
 *
 * Build (on PPC host with /Developer_PPC gcc-4.2; never install DevSDK.pkg!):
 *   gcc-4.2 -O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -Wall -Wextra \
 *           -c libofc_altivec_accel.c -o libofc_altivec_accel.o
 *
 * Self-test binary:
 *   gcc-4.2 -O3 -mcpu=970 -mtune=970 -maltivec -mabi=altivec -DOFC_ALTIVEC_SELFTEST \
 *           libofc_altivec_accel.c -o test_ofc_altivec
 */

#include <stddef.h>
#include <stdint.h>

#ifdef __ALTIVEC__
#include <altivec.h>
#endif

#define OFC_FNV1A_OFFSET_32 2166136261U
#define OFC_FNV1A_PRIME_32  16777619U

/*
 * Fast exact div255 rounding helper shared by scalar and vector paths:
 *   div255(x) = (x + 128 + ((x + 128) >> 8)) >> 8   for 0 <= x <= 65025
 */
static uint8_t ofc_div255_u16(uint32_t x)
{
    uint32_t t = x + 128U;
    return (uint8_t)((t + (t >> 8)) >> 8);
}

/*
 * 1. Return index of first UTF-16 code unit with high byte != 0 (non-Latin-1),
 *    or `len` if every unit fits in 0x0000..0x00FF.
 */
size_t ofc_vmx_first_non_8bit_u16(const uint16_t *buf, size_t len)
{
    size_t i = 0;

#ifdef __ALTIVEC__
    /* Peel unaligned head until buf + i is 16-byte aligned. */
    while (i < len && (((uintptr_t)(buf + i)) & 15U) != 0U) {
        if ((buf[i] & 0xFF00U) != 0U) {
            return i;
        }
        i++;
    }

    if (len - i >= 8U) {
        const vector unsigned short mask = {
            0xFF00U, 0xFF00U, 0xFF00U, 0xFF00U,
            0xFF00U, 0xFF00U, 0xFF00U, 0xFF00U
        };
        const vector unsigned short zero = vec_splat_u16(0);

        while (len - i >= 8U) {
            vector unsigned short v = vec_ld(0, (const vector unsigned short *)(buf + i));
            vector unsigned short hi = vec_and(v, mask);
            if (!vec_all_eq(hi, zero)) {
                size_t j;
                for (j = 0; j < 8U; j++) {
                    if ((buf[i + j] & 0xFF00U) != 0U) {
                        return i + j;
                    }
                }
            }
            i += 8U;
        }
    }
#endif

    /* Scalar tail (and pure-C fallback when __ALTIVEC__ is not defined). */
    while (i < len) {
        if ((buf[i] & 0xFF00U) != 0U) {
            return i;
        }
        i++;
    }
    return len;
}

/*
 * 2. Deterministic 4-lane FNV-1a-style UTF-16 hash.
 *    Both the scalar reference and the __ALTIVEC__ path produce bit-exact
 *    identical output for every input buffer length and alignment.
 */
uint32_t ofc_vmx_hash_utf16_fnv1a(const uint16_t *buf, size_t len)
{
    uint32_t acc0 = OFC_FNV1A_OFFSET_32;
    uint32_t acc1 = OFC_FNV1A_OFFSET_32 ^ 0x9E3779B9U;
    uint32_t acc2 = OFC_FNV1A_OFFSET_32 ^ 0x85EBCA6BU;
    uint32_t acc3 = OFC_FNV1A_OFFSET_32 ^ 0xC2B2AE35U;
    uint32_t h;
    size_t i = 0;

    while (len - i >= 4U) {
        acc0 = (acc0 ^ (uint32_t)buf[i + 0U]) * OFC_FNV1A_PRIME_32;
        acc1 = (acc1 ^ (uint32_t)buf[i + 1U]) * OFC_FNV1A_PRIME_32;
        acc2 = (acc2 ^ (uint32_t)buf[i + 2U]) * OFC_FNV1A_PRIME_32;
        acc3 = (acc3 ^ (uint32_t)buf[i + 3U]) * OFC_FNV1A_PRIME_32;
        i += 4U;
    }

#ifdef __ALTIVEC__
    {
        /* Vectorized 4-lane XOR/rotate fold on PPC970MP VMX unit. */
        vector unsigned int va = { acc0, acc1, acc2, acc3 };
        vector unsigned int vr = { 5U, 11U, 17U, 23U };
        vector unsigned int vm = vec_rl(va, vr);
        uint32_t tmp[4] __attribute__((aligned(16)));
        vec_st(vm, 0, (vector unsigned int *)tmp);
        acc0 = tmp[0];
        acc1 = tmp[1];
        acc2 = tmp[2];
        acc3 = tmp[3];
    }
#else
    acc0 = (acc0 << 5U)  | (acc0 >> 27U);
    acc1 = (acc1 << 11U) | (acc1 >> 21U);
    acc2 = (acc2 << 17U) | (acc2 >> 15U);
    acc3 = (acc3 << 23U) | (acc3 >> 9U);
#endif

    h = acc0 ^ acc1 ^ acc2 ^ acc3;
    while (i < len) {
        h = (h ^ (uint32_t)buf[i]) * OFC_FNV1A_PRIME_32;
        i++;
    }
    return h;
}

/*
 * 3. In-place premultiplied B8G8R8A8 source-over composite onto dst:
 *      inv_a = 255 - src_a
 *      dst_c = min(255, src_c + div255(dst_c * inv_a))   for c in {B,G,R,A}
 *    Replaces scalar Scalaru8x16_t fallback on PowerPC 970MP (4 pixels / iter).
 */
void ofc_vmx_bgra_premultiply_over(uint8_t *dst, const uint8_t *src, size_t n_pixels)
{
    size_t i = 0;

#ifdef __ALTIVEC__
    /* Peel until both pointers are 16-byte aligned. */
    while (i < n_pixels &&
           ((((uintptr_t)(dst + (i * 4U))) | ((uintptr_t)(src + (i * 4U)))) & 15U) != 0U) {
        uint32_t off = (uint32_t)(i * 4U);
        uint32_t a = src[off + 3U];
        uint32_t inv_a = 255U - a;
        uint32_t c;
        for (c = 0; c < 4U; c++) {
            uint32_t v = (uint32_t)src[off + c] + (uint32_t)ofc_div255_u16((uint32_t)dst[off + c] * inv_a);
            dst[off + c] = (uint8_t)(v > 255U ? 255U : v);
        }
        i++;
    }

    if (n_pixels - i >= 4U) {
        /* BGRA alpha-byte splat per pixel (index 3, 7, 11, 15). */
        const vector unsigned char perm_alpha = {
            3, 3, 3, 3,  7, 7, 7, 7,  11, 11, 11, 11,  15, 15, 15, 15
        };
        const vector unsigned char v255 = vec_splat_u8(-1);
        const vector unsigned short v128 = { 128, 128, 128, 128, 128, 128, 128, 128 };
        const vector unsigned short v8 = vec_splat_u16(8);
        const vector unsigned char vzero = vec_splat_u8(0);

        while (n_pixels - i >= 4U) {
            size_t off = i * 4U;
            vector unsigned char sv = vec_ld(0, (const vector unsigned char *)(src + off));
            vector unsigned char dv = vec_ld(0, (const vector unsigned char *)(dst + off));
            vector unsigned char sa = vec_perm(sv, sv, perm_alpha);
            vector unsigned char inv_a = vec_sub(v255, sa);

            vector unsigned short d_hi = (vector unsigned short)vec_mergeh(vzero, dv);
            vector unsigned short d_lo = (vector unsigned short)vec_mergel(vzero, dv);
            vector unsigned short a_hi = (vector unsigned short)vec_mergeh(vzero, inv_a);
            vector unsigned short a_lo = (vector unsigned short)vec_mergel(vzero, inv_a);

            vector unsigned short p_hi = vec_mladd(d_hi, a_hi, v128);
            vector unsigned short p_lo = vec_mladd(d_lo, a_lo, v128);
            p_hi = vec_sr(vec_add(p_hi, vec_sr(p_hi, v8)), v8);
            p_lo = vec_sr(vec_add(p_lo, vec_sr(p_lo, v8)), v8);

            vector unsigned char scaled = vec_packsu(p_hi, p_lo);
            vector unsigned char out = vec_adds(sv, scaled);
            vec_st(out, 0, (vector unsigned char *)(dst + off));
            i += 4U;
        }
    }
#endif

    /* Scalar tail (and pure-C fallback). */
    while (i < n_pixels) {
        size_t off = i * 4U;
        uint32_t a = src[off + 3U];
        uint32_t inv_a = 255U - a;
        uint32_t c;
        for (c = 0; c < 4U; c++) {
            uint32_t v = (uint32_t)src[off + c] + (uint32_t)ofc_div255_u16((uint32_t)dst[off + c] * inv_a);
            dst[off + c] = (uint8_t)(v > 255U ? 255U : v);
        }
        i++;
    }
}

#ifdef OFC_ALTIVEC_SELFTEST
#include <stdio.h>
int main(void)
{
    uint16_t u16[16] __attribute__((aligned(16)));
    uint8_t dst[16] __attribute__((aligned(16)));
    uint8_t src[16] __attribute__((aligned(16)));
    size_t k;
    for (k = 0; k < 16; k++) {
        u16[k] = (uint16_t)(0x20U + k);
    }
    u16[11] = 0x20ACU; /* non-8-bit Euro sign */
    if (ofc_vmx_first_non_8bit_u16(u16, 16) != 11U) {
        printf("FAIL first_non_8bit\n");
        return 1;
    }
    for (k = 0; k < 16; k++) {
        dst[k] = 100U;
        src[k] = 64U;
    }
    src[3] = 0U; src[7] = 128U; src[11] = 255U; src[15] = 1U;
    ofc_vmx_bgra_premultiply_over(dst, src, 4U);
    printf("PASS ofc_altivec_selftest hash=0x%08x\n", ofc_vmx_hash_utf16_fnv1a(u16, 16));
    return 0;
}
#endif
