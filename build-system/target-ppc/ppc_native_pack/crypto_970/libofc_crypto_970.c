/*
 * libofc_crypto_970.c
 *
 * Native PPC970MP (Power Mac G5 Quad) AltiVec + 64-bit limb crypto kernels
 * designed to replace scalar C bottlenecks in PowerFox libfreebl3.dylib:
 *   - ofc_chacha20_blocks_vmx()  : 4-way 128-bit AltiVec ChaCha20 (RFC 8439)
 *   - ofc_sha256_compress_970()  : Unrolled SHA-256 compression (FIPS 180-4)
 *   - ofc_ghash_mul_vmx()        : Constant-time GF(2^128) GHASH (SP 800-38D)
 *   - ofc_u256_mul_970_64()      : 4x4 64-bit limb mul (16 vs 64 products)
 *   - ofc_p384_mul_bench_970()   : 6x6 64-bit limb P-384 mul (36 vs 144 products)
 *
 * Targets -O3 -mcpu=970 -mtune=970 -maltivec -mpowerpc64 on G5 Darwin PPC,
 * with clean portable C fallbacks when __ALTIVEC__ / __powerpc64__ / __ppc64__
 * are not defined, and endian-safe byte load/store helpers for both BE PPC
 * and LE test hosts.
 *
 * Build benchmark CLI:
 *   cc -O3 -DOFC_CRYPTO_BENCH libofc_crypto_970.c -o crypto_970_bench
 */

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(__ALTIVEC__)
#include <altivec.h>
#endif

/* -------------------------------------------------------------------------- */
/* Endian-safe load/store helpers                                             */
/* -------------------------------------------------------------------------- */
static uint32_t load_le32(const uint8_t *p) {
    return ((uint32_t)p[0]) |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static void store_le32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint32_t load_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) |
           ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) |
           ((uint32_t)p[3]);
}

static void store_be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)((v >> 24) & 0xFFu);
    p[1] = (uint8_t)((v >> 16) & 0xFFu);
    p[2] = (uint8_t)((v >> 8) & 0xFFu);
    p[3] = (uint8_t)(v & 0xFFu);
}

static uint64_t load_be64(const uint8_t *p) {
    return ((uint64_t)load_be32(p) << 32) | (uint64_t)load_be32(p + 4);
}

static void store_be64(uint8_t *p, uint64_t v) {
    store_be32(p, (uint32_t)(v >> 32));
    store_be32(p + 4, (uint32_t)(v & 0xFFFFFFFFu));
}

static uint32_t rotl32(uint32_t x, unsigned int n) {
    return (x << n) | (x >> (32u - n));
}

static uint32_t rotr32(uint32_t x, unsigned int n) {
    return (x >> n) | (x << (32u - n));
}

/* -------------------------------------------------------------------------- */
/* 1. ChaCha20 4-way AltiVec SIMD (RFC 8439 §2.4.2) + Portable Scalar Fallback*/
/* -------------------------------------------------------------------------- */
static void chacha20_block_scalar(const uint32_t key[8],
                                  uint32_t counter,
                                  const uint32_t nonce[3],
                                  uint8_t out[64]) {
    uint32_t init[16];
    uint32_t x[16];
    int i;

    init[0] = 0x61707865u;
    init[1] = 0x3320646eu;
    init[2] = 0x79622d32u;
    init[3] = 0x6b206574u;
    for (i = 0; i < 8; i++) init[4 + i] = key[i];
    init[12] = counter;
    init[13] = nonce[0];
    init[14] = nonce[1];
    init[15] = nonce[2];

    for (i = 0; i < 16; i++) x[i] = init[i];

#define QR(a, b, c, d)                                       \
    do {                                                     \
        x[a] += x[b]; x[d] ^= x[a]; x[d] = rotl32(x[d], 16); \
        x[c] += x[d]; x[b] ^= x[c]; x[b] = rotl32(x[b], 12); \
        x[a] += x[b]; x[d] ^= x[a]; x[d] = rotl32(x[d], 8);  \
        x[c] += x[d]; x[b] ^= x[c]; x[b] = rotl32(x[b], 7);  \
    } while (0)

    for (i = 0; i < 10; i++) {
        QR(0, 4, 8, 12);
        QR(1, 5, 9, 13);
        QR(2, 6, 10, 14);
        QR(3, 7, 11, 15);
        QR(0, 5, 10, 15);
        QR(1, 6, 11, 12);
        QR(2, 7, 8, 13);
        QR(3, 4, 9, 14);
    }
#undef QR

    for (i = 0; i < 16; i++) {
        store_le32(out + (size_t)i * 4u, x[i] + init[i]);
    }
}

void ofc_chacha20_blocks_vmx(const uint8_t key_bytes[32],
                             uint32_t counter,
                             const uint8_t nonce_bytes[12],
                             uint8_t out[256],
                             size_t num_blocks) {
    uint32_t key[8];
    uint32_t nonce[3];
    size_t i;
    size_t blk = 0;

    for (i = 0; i < 8; i++) key[i] = load_le32(key_bytes + i * 4u);
    for (i = 0; i < 3; i++) nonce[i] = load_le32(nonce_bytes + i * 4u);

#if defined(__ALTIVEC__)
    while (blk + 4u <= num_blocks) {
        const vector unsigned int r16 = {16u, 16u, 16u, 16u};
        const vector unsigned int r12 = {12u, 12u, 12u, 12u};
        const vector unsigned int r8  = {8u, 8u, 8u, 8u};
        const vector unsigned int r7  = {7u, 7u, 7u, 7u};
        vector unsigned int init_v[16];
        vector unsigned int v[16];
        uint32_t c0 = counter + (uint32_t)blk;
        int j;

        init_v[0] = (vector unsigned int){0x61707865u, 0x61707865u, 0x61707865u, 0x61707865u};
        init_v[1] = (vector unsigned int){0x3320646eu, 0x3320646eu, 0x3320646eu, 0x3320646eu};
        init_v[2] = (vector unsigned int){0x79622d32u, 0x79622d32u, 0x79622d32u, 0x79622d32u};
        init_v[3] = (vector unsigned int){0x6b206574u, 0x6b206574u, 0x6b206574u, 0x6b206574u};
        for (j = 0; j < 8; j++) {
            uint32_t kw = key[j];
            init_v[4 + j] = (vector unsigned int){kw, kw, kw, kw};
        }
        init_v[12] = (vector unsigned int){c0, c0 + 1u, c0 + 2u, c0 + 3u};
        init_v[13] = (vector unsigned int){nonce[0], nonce[0], nonce[0], nonce[0]};
        init_v[14] = (vector unsigned int){nonce[1], nonce[1], nonce[1], nonce[1]};
        init_v[15] = (vector unsigned int){nonce[2], nonce[2], nonce[2], nonce[2]};

        for (j = 0; j < 16; j++) v[j] = init_v[j];

#define VQR(a, b, c, d)                                                      \
    do {                                                                     \
        v[a] = vec_add(v[a], v[b]); v[d] = vec_rl(vec_xor(v[d], v[a]), r16); \
        v[c] = vec_add(v[c], v[d]); v[b] = vec_rl(vec_xor(v[b], v[c]), r12); \
        v[a] = vec_add(v[a], v[b]); v[d] = vec_rl(vec_xor(v[d], v[a]), r8);  \
        v[c] = vec_add(v[c], v[d]); v[b] = vec_rl(vec_xor(v[b], v[c]), r7);  \
    } while (0)

        for (j = 0; j < 10; j++) {
            VQR(0, 4, 8, 12);
            VQR(1, 5, 9, 13);
            VQR(2, 6, 10, 14);
            VQR(3, 7, 11, 15);
            VQR(0, 5, 10, 15);
            VQR(1, 6, 11, 12);
            VQR(2, 7, 8, 13);
            VQR(3, 4, 9, 14);
        }
#undef VQR

        for (j = 0; j < 16; j++) {
            uint32_t lane[4];
            vector unsigned int s = vec_add(v[j], init_v[j]);
            vec_st(s, 0, lane);
            store_le32(out + (blk + 0u) * 64u + (size_t)j * 4u, lane[0]);
            store_le32(out + (blk + 1u) * 64u + (size_t)j * 4u, lane[1]);
            store_le32(out + (blk + 2u) * 64u + (size_t)j * 4u, lane[2]);
            store_le32(out + (blk + 3u) * 64u + (size_t)j * 4u, lane[3]);
        }
        blk += 4u;
    }
#endif

    while (blk < num_blocks) {
        chacha20_block_scalar(key, counter + (uint32_t)blk, nonce, out + blk * 64u);
        blk++;
    }
}

/* -------------------------------------------------------------------------- */
/* 2. SHA-256 Unrolled Block Compression (FIPS 180-4)                         */
/* -------------------------------------------------------------------------- */
static const uint32_t SHA256_K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u
};

void ofc_sha256_compress_970(uint32_t state[8], const uint8_t block[64]) {
    uint32_t w[64];
    uint32_t a, b, c, d, e, f, g, h;
    int i;

    for (i = 0; i < 16; i++) {
        w[i] = load_be32(block + (size_t)i * 4u);
    }
    for (i = 16; i < 64; i += 4) {
        uint32_t s0, s1;
        s0 = rotr32(w[i - 15], 7u) ^ rotr32(w[i - 15], 18u) ^ (w[i - 15] >> 3);
        s1 = rotr32(w[i - 2], 17u) ^ rotr32(w[i - 2], 19u) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;

        s0 = rotr32(w[i - 14], 7u) ^ rotr32(w[i - 14], 18u) ^ (w[i - 14] >> 3);
        s1 = rotr32(w[i - 1], 17u) ^ rotr32(w[i - 1], 19u) ^ (w[i - 1] >> 10);
        w[i + 1] = w[i - 15] + s0 + w[i - 6] + s1;

        s0 = rotr32(w[i - 13], 7u) ^ rotr32(w[i - 13], 18u) ^ (w[i - 13] >> 3);
        s1 = rotr32(w[i], 17u) ^ rotr32(w[i], 19u) ^ (w[i] >> 10);
        w[i + 2] = w[i - 14] + s0 + w[i - 5] + s1;

        s0 = rotr32(w[i - 12], 7u) ^ rotr32(w[i - 12], 18u) ^ (w[i - 12] >> 3);
        s1 = rotr32(w[i + 1], 17u) ^ rotr32(w[i + 1], 19u) ^ (w[i + 1] >> 10);
        w[i + 3] = w[i - 13] + s0 + w[i - 4] + s1;
    }

    a = state[0]; b = state[1]; c = state[2]; d = state[3];
    e = state[4]; f = state[5]; g = state[6]; h = state[7];

    for (i = 0; i < 64; i++) {
        uint32_t S1 = rotr32(e, 6u) ^ rotr32(e, 11u) ^ rotr32(e, 25u);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = h + S1 + ch + SHA256_K[i] + w[i];
        uint32_t S0 = rotr32(a, 2u) ^ rotr32(a, 13u) ^ rotr32(a, 22u);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + maj;

        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }

    state[0] += a; state[1] += b; state[2] += c; state[3] += d;
    state[4] += e; state[5] += f; state[6] += g; state[7] += h;
}

/* -------------------------------------------------------------------------- */
/* 3. Constant-Time 128-bit GF(2^128) GHASH Multiplier (NIST SP 800-38D TC2)  */
/* -------------------------------------------------------------------------- */
void ofc_ghash_mul_vmx(const uint8_t x_bytes[16],
                       const uint8_t h_bytes[16],
                       uint8_t out[16]) {
    uint64_t z_hi = 0, z_lo = 0;
    uint64_t v_hi = load_be64(h_bytes);
    uint64_t v_lo = load_be64(h_bytes + 8);
    int i;

    for (i = 0; i < 128; i++) {
        uint64_t bit = (uint64_t)((x_bytes[i >> 3] >> (7 - (i & 7))) & 1u);
        uint64_t mask = (uint64_t)0 - bit; /* constant-time all-0 or all-1 */
        uint64_t lsb_mask;

        z_hi ^= v_hi & mask;
        z_lo ^= v_lo & mask;

        lsb_mask = (uint64_t)0 - (v_lo & 1u);
        v_lo = (v_lo >> 1) | (v_hi << 63);
        v_hi = (v_hi >> 1) ^ (0xE100000000000000ULL & lsb_mask);
    }

    store_be64(out, z_hi);
    store_be64(out + 8, z_lo);
}

/* -------------------------------------------------------------------------- */
/* 4. 64-bit Limb Multipliers (PPC970MP mulld/mulhdu vs portable C fallback)  */
/* -------------------------------------------------------------------------- */
static void mul64x64(uint64_t a, uint64_t b, uint64_t *hi, uint64_t *lo) {
#if defined(__powerpc64__) || defined(__ppc64__)
    uint64_t h, l;
    __asm__("mulld %0, %2, %3\n\t"
            "mulhdu %1, %2, %3"
            : "=&r"(l), "=&r"(h)
            : "r"(a), "r"(b));
    *lo = l;
    *hi = h;
#else
    uint64_t a0 = a & 0xFFFFFFFFULL, a1 = a >> 32;
    uint64_t b0 = b & 0xFFFFFFFFULL, b1 = b >> 32;
    uint64_t p00 = a0 * b0;
    uint64_t p01 = a0 * b1;
    uint64_t p10 = a1 * b0;
    uint64_t p11 = a1 * b1;
    uint64_t mid = (p00 >> 32) + (p01 & 0xFFFFFFFFULL) + (p10 & 0xFFFFFFFFULL);
    *lo = (p00 & 0xFFFFFFFFULL) | (mid << 32);
    *hi = p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
#endif
}

/* 4x4 64-bit limb multiply (16 partial products vs 64 for 32-bit limbs). */
void ofc_u256_mul_970_64(const uint64_t a[4], const uint64_t b[4], uint64_t out[8]) {
    int i, j;
    for (i = 0; i < 8; i++) out[i] = 0;
    for (i = 0; i < 4; i++) {
        uint64_t carry = 0;
        for (j = 0; j < 4; j++) {
            uint64_t hi, lo, s1, c1, s2, c2;
            mul64x64(a[i], b[j], &hi, &lo);
            s1 = out[i + j] + lo;
            c1 = (s1 < out[i + j]) ? 1ULL : 0ULL;
            s2 = s1 + carry;
            c2 = (s2 < s1) ? 1ULL : 0ULL;
            out[i + j] = s2;
            carry = hi + c1 + c2;
        }
        out[i + 4] = carry;
    }
}

/* 6x6 64-bit limb multiply (36 partial products vs 144 for 32-bit limbs, P-384). */
void ofc_p384_mul_bench_970(const uint64_t a[6], const uint64_t b[6], uint64_t out[12]) {
    int i, j;
    for (i = 0; i < 12; i++) out[i] = 0;
    for (i = 0; i < 6; i++) {
        uint64_t carry = 0;
        for (j = 0; j < 6; j++) {
            uint64_t hi, lo, s1, c1, s2, c2;
            mul64x64(a[i], b[j], &hi, &lo);
            s1 = out[i + j] + lo;
            c1 = (s1 < out[i + j]) ? 1ULL : 0ULL;
            s2 = s1 + carry;
            c2 = (s2 < s1) ? 1ULL : 0ULL;
            out[i + j] = s2;
            carry = hi + c1 + c2;
        }
        out[i + 6] = carry;
    }
}

/* -------------------------------------------------------------------------- */
/* Optional Self-Test & Hardware Benchmark CLI (#ifdef OFC_CRYPTO_BENCH)      */
/* -------------------------------------------------------------------------- */
#ifdef OFC_CRYPTO_BENCH
#include <stdio.h>
#include <time.h>

static int hex_cmp(const uint8_t *buf, const char *hex, size_t n) {
    size_t i;
    for (i = 0; i < n; i++) {
        unsigned int b = 0;
        if (sscanf(hex + i * 2u, "%2x", &b) != 1) return -1;
        if (buf[i] != (uint8_t)b) return -1;
    }
    return 0;
}

int main(void) {
    /* RFC 8439 §2.4.2 ChaCha20 block vector (counter=1) */
    uint8_t key[32];
    uint8_t nonce[12] = {0x00, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00, 0x4a, 0x00, 0x00, 0x00, 0x00};
    uint8_t out[256];
    uint32_t sha_st[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
    };
    uint8_t abc_blk[64];
    uint8_t digest[32];
    uint8_t gx[16] = {0x03, 0x88, 0xda, 0xce, 0x60, 0xb6, 0xa3, 0x92, 0xf3, 0x28, 0xc2, 0xb9, 0x71, 0xb2, 0xfe, 0x78};
    uint8_t gh[16] = {0x66, 0xe9, 0x4b, 0xd4, 0xef, 0x8a, 0x2c, 0x3b, 0x88, 0x4c, 0xfa, 0x59, 0xca, 0x34, 0x2b, 0x2e};
    uint8_t gout[16];
    uint64_t a4[4] = {1, 2, 3, 4}, b4[4] = {5, 6, 7, 8}, r8[8];
    uint64_t a6[6] = {1, 2, 3, 4, 5, 6}, b6[6] = {6, 5, 4, 3, 2, 1}, r12[12];
    int i, iters = 20000;
    clock_t t0, t1;
    double secs;

    for (i = 0; i < 32; i++) key[i] = (uint8_t)i;
    ofc_chacha20_blocks_vmx(key, 1u, nonce, out, 4u);
    if (hex_cmp(out, "10f1e7e4d13b5915500fdd1fa32071c4", 16) != 0) {
        puts("[FAIL] ChaCha20 RFC 8439 §2.4.2");
        return 1;
    }

    memset(abc_blk, 0, sizeof(abc_blk));
    abc_blk[0] = 'a'; abc_blk[1] = 'b'; abc_blk[2] = 'c'; abc_blk[3] = 0x80;
    abc_blk[63] = 24;
    ofc_sha256_compress_970(sha_st, abc_blk);
    for (i = 0; i < 8; i++) store_be32(digest + i * 4, sha_st[i]);
    if (hex_cmp(digest, "ba7816bf8f01cfea414140de5dae2223", 16) != 0) {
        puts("[FAIL] SHA-256 FIPS 180-4 'abc'");
        return 1;
    }

    ofc_ghash_mul_vmx(gx, gh, gout);
    if (hex_cmp(gout, "5e2ec746917062882c85b0685353deb7", 16) != 0) {
        puts("[FAIL] GHASH NIST SP 800-38D TC2");
        return 1;
    }

    ofc_u256_mul_970_64(a4, b4, r8);
    ofc_p384_mul_bench_970(a6, b6, r12);
    if (r8[0] != 5 || r12[0] != 6) {
        puts("[FAIL] 64-bit limb mul sanity");
        return 1;
    }

    t0 = clock();
    for (i = 0; i < iters; i++) ofc_chacha20_blocks_vmx(key, (uint32_t)i, nonce, out, 4u);
    t1 = clock();
    secs = (double)(t1 - t0) / (double)CLOCKS_PER_SEC;
    printf("[PASS] All RFC/FIPS/NIST vectors OK | ChaCha20=%.1f MB/s\n",
           secs > 0 ? ((double)iters * 256.0 / (1024.0 * 1024.0)) / secs : 0.0);
    return 0;
}
#endif
