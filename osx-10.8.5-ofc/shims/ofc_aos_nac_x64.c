/*
 * ofc_aos_nac_x64.c -- OS X 10.8.5 x86_64 FairPlay NAC Session Helper.
 *
 * Pure Darwin ABI (zero host/glibc headers) so it cross-compiles cleanly
 * with clang -target x86_64-apple-darwin12 + ld64-253.9 against root64 libs.
 *
 * Zero user credentials are accepted or passed.
 */
typedef unsigned long size_t;
typedef long ssize_t;
typedef void *id;
typedef void *Class;
typedef void *SEL;

#define RTLD_LAZY 0x1

extern void *dlopen(const char *path, int mode);
extern char *dlerror(void);
extern ssize_t write(int fd, const void *buf, size_t count);
extern Class objc_getClass(const char *name);
extern SEL sel_registerName(const char *str);
extern id objc_msgSend(id self, SEL op, ...);

static size_t cstrlen(const char *s) {
    size_t n = 0;
    if (!s) return 0;
    while (s[n]) n++;
    return n;
}

static void write_str(int fd, const char *s) {
    size_t n = cstrlen(s);
    if (n > 0) (void)write(fd, s, n);
}

static int is_safe_client_id(const char *s) {
    size_t i, n;
    if (!s || !s[0]) return 0;
    n = cstrlen(s);
    if (n > 128) return 0;
    for (i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        int ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                 (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!ok) return 0;
    }
    return 1;
}

int main(int argc, char **argv) {
    const char *client_id = "com.apple.preferences.icloud";
    if (argc >= 2 && is_safe_client_id(argv[1])) {
        client_id = argv[1];
    }

    if (!dlopen("/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation", RTLD_LAZY)) {
        write_str(2, "ofc_aos_nac_x64: dlopen Foundation failed: ");
        write_str(2, dlerror());
        write_str(2, "\n");
        return 2;
    }
    if (!dlopen("/System/Library/PrivateFrameworks/AOSKit.framework/Versions/A/AOSKit", RTLD_LAZY)) {
        write_str(2, "ofc_aos_nac_x64: dlopen AOSKit failed: ");
        write_str(2, dlerror());
        write_str(2, "\n");
        return 3;
    }

    Class poolCls = objc_getClass("NSAutoreleasePool");
    id pool = ((id (*)(id, SEL))objc_msgSend)(
        ((id (*)(id, SEL))objc_msgSend)((id)poolCls, sel_registerName("alloc")),
        sel_registerName("init"));

    Class strCls = objc_getClass("NSString");
    id nsClient = ((id (*)(id, SEL, const char *))objc_msgSend)(
        (id)strCls, sel_registerName("stringWithUTF8String:"), client_id);

    Class tmCls = objc_getClass("AOSThreadManager");
    if (!tmCls) {
        write_str(2, "ofc_aos_nac_x64: AOSThreadManager class missing\n");
        ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
        return 4;
    }
    id tm = ((id (*)(id, SEL))objc_msgSend)((id)tmCls, sel_registerName("sharedManager"));
    if (!tm) {
        write_str(2, "ofc_aos_nac_x64: sharedManager returned nil\n");
        ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
        return 5;
    }

    id sess = ((id (*)(id, SEL, id))objc_msgSend)(
        tm, sel_registerName("_generateSignUpSessionInfoForClient:"), nsClient);
    if (!sess) {
        write_str(2, "ofc_aos_nac_x64: _generateSignUpSessionInfoForClient: returned nil\n");
        ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
        return 6;
    }

    int isStr = ((int (*)(id, SEL, Class))objc_msgSend)(
        sess, sel_registerName("isKindOfClass:"), strCls);
    if (!isStr) {
        id cname = ((id (*)(id, SEL))objc_msgSend)(sess, sel_registerName("className"));
        const char *cn = cname ? ((const char *(*)(id, SEL))objc_msgSend)(cname, sel_registerName("UTF8String")) : "?";
        write_str(2, "ofc_aos_nac_x64: unexpected return class=");
        write_str(2, cn);
        write_str(2, "\n");
        ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
        return 7;
    }

    const char *utf8 = ((const char *(*)(id, SEL))objc_msgSend)(sess, sel_registerName("UTF8String"));
    if (!utf8 || !utf8[0]) {
        write_str(2, "ofc_aos_nac_x64: empty session string\n");
        ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
        return 8;
    }

    write_str(1, utf8);
    ((void (*)(id, SEL))objc_msgSend)(pool, sel_registerName("drain"));
    return 0;
}
