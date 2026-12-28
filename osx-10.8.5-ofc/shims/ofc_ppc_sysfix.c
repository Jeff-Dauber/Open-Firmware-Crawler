/*
 * ofc_ppc_sysfix.c -- Pure-C PPC32 compatibility dylib for Mac OS X 10.8.5 PPC
 * (Build 12F45-OFC2-RC1).
 *
 * Intentionally pure C (no Objective-C metadata / __OBJC,__image_info) so it
 * can be loaded safely into Objective-C GC, non-GC, GUI, CLI, and privileged
 * processes via LC_LOAD_DYLIB without runtime compatibility conflicts.
 *
 * Resolves 16 missing `-undefined dynamic_lookup` symbols left unlinked by
 * ML-PPC's framework rebuilds so dyld binds frameworks/preference panes cleanly:
 *   - AOSKit.framework (3): KxmB0CKvgWt, nDYmeMqvWb, t1BoNctgaUu66
 *       Returns OFC_ERR_UNAVAIL (-42001) / 0 on finalize. Never spoofs
 *       FairPlay/SMC hardware attestation or generates synthetic tokens.
 *   - UniversalAccess.framework (1): _ZoomWindowPreferences (Mach-O symbol
 *       `__ZoomWindowPreferences`, called via `bl` at 0x2f04 followed by
 *       NULL check `cmplwi r3, 0`). Returns NULL.
 *   - MediaControlSender.framework (12): AirPlay FairPlay stubs returning
 *       OFC_ERR_UNAVAIL (-42001). Never spoofs DRM/AirPlay checks.
 */

#include <stddef.h>

#define OFC_ERR_UNAVAIL (-42001)
#define OFC_EXPORT __attribute__((visibility("default")))

/* --- AOSKit.framework (3) --- */

OFC_EXPORT
int KxmB0CKvgWt(const void *cert, unsigned long cert_len,
                void **ctx_out, void **init_out, unsigned long *init_len_out) {
    (void)cert;
    (void)cert_len;
    if (ctx_out) *ctx_out = (void *)0;
    if (init_out) *init_out = (void *)0;
    if (init_len_out) *init_len_out = 0UL;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int nDYmeMqvWb(void *ctx, const void *session_info, unsigned long session_info_len) {
    (void)ctx;
    (void)session_info;
    (void)session_info_len;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int t1BoNctgaUu66(void *ctx, const void *in_buf, unsigned long in_len,
                  void **out_buf, unsigned long *out_len) {
    (void)ctx;
    (void)in_buf;
    (void)in_len;
    if (out_buf) *out_buf = (void *)0;
    if (out_len) *out_len = 0UL;
    return 0;
}

/* --- UniversalAccess.framework (1) --- */
/* C identifier `_ZoomWindowPreferences` -> Mach-O symbol `__ZoomWindowPreferences` */

OFC_EXPORT
void *_ZoomWindowPreferences(int arg) {
    (void)arg;
    return (void *)0;
}

/* --- MediaControlSender.framework (12) --- */

OFC_EXPORT
int Dk7hjUuq(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int IPaI1oem5iL(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int Mib5yocT(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int U4HBs(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int VBAEFt(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int XoN3GgjZNCvkN1T8I3(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int aMoe8v8GNE9T(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int cp2g1b9ro(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int gQblcfSzZBQsYCCV(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int h4BvW7X(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int jEHf8Xzsv8K(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}

OFC_EXPORT
int xOvZekdnwD6(void *a, void *b, void *c, void *d) {
    (void)a; (void)b; (void)c; (void)d;
    return OFC_ERR_UNAVAIL;
}
