/*
 * ofc_aos_nac_shim.m -- PPC32 AOSKit missing-symbol dyld crash guard (-42001).
 *
 * Root cause fixed (OS X 10.8.5 PPC Build 12F45-OFC2-RC1):
 *   ML-PPC rebuilt AOSKit.framework (ppc) without Apple's closed-source
 *   libnac.a, leaving 3 unresolved dynamic_lookup symbols:
 *     - _KxmB0CKvgWt  (NACInit, called at AOSKit 0x0001a88c)
 *     - _nDYmeMqvWb   (NACKeyEstablishment, called at AOSKit 0x0001adcc)
 *     - _t1BoNctgaUu66 (NACSign/finalize, called at AOSKit 0x0001ae6c)
 *   When com.apple.iCloudHelper executes _generateSignUpSessionInfoForClient:,
 *   lazy binding hits _KxmB0CKvgWt and dyld aborts with Trace/BPT trap: 5
 *   (SIGTRAP), causing System Preferences -> iCloud to silently stop spinning.
 *
 * Two-layer cure:
 *   1. Exports KxmB0CKvgWt, nDYmeMqvWb (returning -42001) and t1BoNctgaUu66
 *      (returning 0) so AOSKit never crashes in dyld.
 *   2. Swizzles -[AOSThreadManager _generateSignUpSessionInfoForClient:] to
 *      spawn /usr/local/ofc/ofc_aos_nac_x64 (via reroute64 + root64 AOSKit)
 *      with a 15s watchdog and ZERO user credentials to fetch a genuine
 *      device-level X-Mme-Nas-Session token, falling back cleanly to nil
 *      if unavailable so runBuddyLoginThreadWithContext: (0x000174c4) proceeds.
 */

#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <crt_externs.h>
#include <mach-o/dyld.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#define OFC_NAC_X64_HELPER "/usr/local/ofc/ofc_aos_nac_x64"
#define OFC_NAC_ERR_UNAVAIL (-42001)
#define OFC_NAC_MAX_TOKEN_BYTES 16384
#define OFC_NAC_TIMEOUT_MS 15000

/* Exported global symbols resolving AOSKit's -undefined dynamic_lookup stubs */
__attribute__((visibility("default")))
int KxmB0CKvgWt(const void *cert, size_t cert_len,
                void **ctx_out, void **init_out, size_t *init_len_out) {
    (void)cert;
    (void)cert_len;
    if (ctx_out) *ctx_out = NULL;
    if (init_out) *init_out = NULL;
    if (init_len_out) *init_len_out = 0;
    return OFC_NAC_ERR_UNAVAIL;
}

__attribute__((visibility("default")))
int nDYmeMqvWb(void *ctx, const void *session_info, size_t session_info_len) {
    (void)ctx;
    (void)session_info;
    (void)session_info_len;
    return OFC_NAC_ERR_UNAVAIL;
}

__attribute__((visibility("default")))
int t1BoNctgaUu66(void *ctx, const void *in_buf, size_t in_len,
                  void **out_buf, size_t *out_len) {
    (void)ctx;
    (void)in_buf;
    (void)in_len;
    if (out_buf) *out_buf = NULL;
    if (out_len) *out_len = 0;
    return 0;
}

static void sanitize_client_id(const char *in, char *out, size_t out_sz) {
    size_t i, j = 0;
    if (!in || !in[0]) {
        strncpy(out, "com.apple.preferences.icloud", out_sz - 1);
        out[out_sz - 1] = '\0';
        return;
    }
    for (i = 0; in[i] && j + 1 < out_sz && j < 128; i++) {
        unsigned char c = (unsigned char)in[i];
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
            (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
            out[j++] = (char)c;
        }
    }
    if (j == 0) {
        strncpy(out, "com.apple.preferences.icloud", out_sz - 1);
        out[out_sz - 1] = '\0';
    } else {
        out[j] = '\0';
    }
}

static int run_x64_nac_helper(const char *client_id, char *buf, size_t buf_sz) {
    int pfd[2];
    pid_t pid = -1;
    posix_spawn_file_actions_t fa;
    char arg_client[136];
    char *argv[3];
    size_t total = 0;
    int status = 0;
    int waited = 0;

    if (access(OFC_NAC_X64_HELPER, X_OK) != 0) {
        return -1;
    }
    sanitize_client_id(client_id, arg_client, sizeof(arg_client));
    argv[0] = (char *)OFC_NAC_X64_HELPER;
    argv[1] = arg_client;
    argv[2] = NULL;

    if (pipe(pfd) != 0) {
        return -2;
    }
    if (fcntl(pfd[0], F_SETFL, O_NONBLOCK) < 0) {
        /* ignore */
    }

    posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_adddup2(&fa, pfd[1], STDOUT_FILENO);
    posix_spawn_file_actions_addclose(&fa, pfd[0]);
    posix_spawn_file_actions_addclose(&fa, pfd[1]);

    int sp = posix_spawn(&pid, OFC_NAC_X64_HELPER, &fa, NULL, argv, *_NSGetEnviron());
    posix_spawn_file_actions_destroy(&fa);
    close(pfd[1]);
    if (sp != 0) {
        close(pfd[0]);
        fprintf(stderr, "[OFC-NAC] posix_spawn(%s) failed: %d\n", OFC_NAC_X64_HELPER, sp);
        return -3;
    }

    int elapsed_ms = 0;
    while (total + 1 < buf_sz && elapsed_ms < OFC_NAC_TIMEOUT_MS) {
        struct pollfd pf;
        pf.fd = pfd[0];
        pf.events = POLLIN | POLLHUP | POLLERR;
        pf.revents = 0;
        int pr = poll(&pf, 1, 250);
        if (pr > 0) {
            ssize_t n = read(pfd[0], buf + total, buf_sz - 1 - total);
            if (n > 0) {
                total += (size_t)n;
                continue;
            }
            if (n == 0) {
                break;
            }
            if (errno != EAGAIN && errno != EINTR) {
                break;
            }
        } else if (pr < 0 && errno != EINTR) {
            break;
        }
        elapsed_ms += 250;
        if (waitpid(pid, &status, WNOHANG) == pid) {
            waited = 1;
            /* drain remaining bytes */
            for (;;) {
                ssize_t n = read(pfd[0], buf + total, buf_sz - 1 - total);
                if (n > 0) total += (size_t)n;
                else break;
            }
            break;
        }
    }
    close(pfd[0]);

    if (!waited) {
        if (elapsed_ms >= OFC_NAC_TIMEOUT_MS) {
            kill(pid, SIGKILL);
        }
        waitpid(pid, &status, 0);
    }

    /* trim trailing whitespace */
    while (total > 0 && (buf[total - 1] == '\n' || buf[total - 1] == '\r' ||
                         buf[total - 1] == ' ' || buf[total - 1] == '\t')) {
        total--;
    }
    buf[total] = '\0';

    if (WIFEXITED(status) && WEXITSTATUS(status) == 0 && total >= 16) {
        return (int)total;
    }
    fprintf(stderr, "[OFC-NAC] helper rc=%d bytes=%lu\n",
            WIFEXITED(status) ? WEXITSTATUS(status) : -1,
            (unsigned long)total);
    return -4;
}

static IMP g_orig_gen_session_imp = NULL;

static id ofc_gen_signup_session_info(id self, SEL _cmd, id clientID) {
    const char *enable_env = getenv("OFC_ENABLE_X64_NAC");
    const char *cid = NULL;

    if (clientID != nil && [clientID isKindOfClass:[NSString class]]) {
        cid = [(NSString *)clientID UTF8String];
    }

    if (enable_env && enable_env[0] == '1') {
        char *tok = (char *)malloc(OFC_NAC_MAX_TOKEN_BYTES);
        if (tok) {
            int n = run_x64_nac_helper(cid, tok, OFC_NAC_MAX_TOKEN_BYTES);
            if (n > 0) {
                NSString *nsTok = [NSString stringWithUTF8String:tok];
                free(tok);
                if (nsTok != nil && [nsTok length] >= 16) {
                    fprintf(stderr, "[OFC-NAC] x64 NAC session generated (%lu bytes) for %s\n",
                            (unsigned long)[nsTok length], cid ? cid : "(default)");
                    SEL setSel = sel_registerName("_setCachedSignUpSessionInfo:");
                    if ([self respondsToSelector:setSel]) {
                        ((void (*)(id, SEL, id))objc_msgSend)(self, setSel, nsTok);
                    }
                    return nsTok;
                }
            } else {
                free(tok);
            }
        }
    }

    fprintf(stderr, "[OFC-NAC] x64 NAC unavailable; returning nil cleanly (no SIGTRAP)\n");
    return nil;
}

static int g_swizzled = 0;

static void ofc_try_swizzle_aos(void) {
    if (g_swizzled) return;
    Class tmCls = objc_getClass("AOSThreadManager");
    if (tmCls != Nil) {
        SEL sel = sel_registerName("_generateSignUpSessionInfoForClient:");
        Method m = class_getInstanceMethod(tmCls, sel);
        if (m != NULL) {
            g_orig_gen_session_imp = method_setImplementation(m, (IMP)ofc_gen_signup_session_info);
            g_swizzled = 1;
            fprintf(stderr, "[OFC-NAC] swizzled -[AOSThreadManager _generateSignUpSessionInfoForClient:]\n");
        }
    }
}

static void ofc_on_image_added(const struct mach_header *mh, intptr_t slide) {
    (void)mh;
    (void)slide;
    if (!g_swizzled) {
        ofc_try_swizzle_aos();
    }
}

__attribute__((constructor))
static void ofc_aos_nac_shim_init(void) {
    static int done = 0;
    if (done) return;
    done = 1;

    ofc_try_swizzle_aos();
    if (!g_swizzled) {
        _dyld_register_func_for_add_image(ofc_on_image_added);
    }
}
