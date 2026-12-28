/*
 * ofc_commerce_mdfix.c -- x86_64 Shim for OS X 10.8.5 App Store / storeagent.
 *
 * Root cause fixed:
 *   On 10.8.5-OFC2, com.apple.metadata.mds.plist (Spotlight) is quarantined to
 *   prevent first-boot CPU/thermal storms on PowerPC G5 LCS systems.
 *   Both CKSoftwareMap (root64 CommerceKit Pisa-135.34) and ISSoftwareMap
 *   (legacy CommerceKit) create a dispatch_semaphore_t (_mdSemaphore /
 *   _loadSemaphore) initialized to 0 and wait on MDQueryExecute() ->
 *   kMDQueryDidFinishNotification. With mds offline, that notification never
 *   fires, causing every App Store / storeagent call (including sign-in) to
 *   stall 10s with "timed out waiting for mdSemaphore" or deadlock forever.
 *
 * Safe behavior:
 *   1. Probes bootstrap_look_up(bootstrap_port, "com.apple.metadata.mds").
 *      If Spotlight IS running, leaves original _startMDQuery untouched.
 *   2. If Spotlight is offline, swizzles -[CKSoftwareMap _startMDQuery] and
 *      -[ISSoftwareMap _startMDQuery] to mark _isLoaded = 1, ensure
 *      _applications is initialized, and immediately signal _mdSemaphore /
 *      _loadSemaphore (zero hang, zero Spotlight storm).
 *
 * Pure Darwin ABI (zero host/glibc headers).
 */
typedef unsigned long size_t;
typedef long ssize_t;
typedef int kern_return_t;
typedef unsigned int mach_port_t;
typedef long ptrdiff_t;
typedef void *id;
typedef void *Class;
typedef void *SEL;
typedef void *Method;
typedef void *Ivar;
typedef void *IMP;
typedef void *dispatch_semaphore_t;

extern mach_port_t bootstrap_port;
extern kern_return_t bootstrap_look_up(mach_port_t bp, const char *service_name, mach_port_t *sp);
extern kern_return_t mach_port_deallocate(mach_port_t task, mach_port_t name);
extern mach_port_t mach_task_self_;

extern ssize_t write(int fd, const void *buf, size_t count);
extern long dispatch_semaphore_signal(dispatch_semaphore_t dsema);

extern Class objc_getClass(const char *name);
extern Class object_getClass(id obj);
extern SEL sel_registerName(const char *str);
extern Method class_getInstanceMethod(Class cls, SEL name);
extern IMP method_setImplementation(Method m, IMP imp);
extern Ivar class_getInstanceVariable(Class cls, const char *name);
extern ptrdiff_t ivar_getOffset(Ivar v);
extern id objc_msgSend(id self, SEL op, ...);
extern void _dyld_register_func_for_add_image(void (*func)(const void *mh, long vmaddr_slide));

static size_t cstrlen(const char *s) {
    size_t n = 0;
    if (!s) return 0;
    while (s[n]) n++;
    return n;
}

static void log_err(const char *s) {
    size_t n = cstrlen(s);
    if (n > 0) (void)write(2, s, n);
}

static int is_mds_available(void) {
    mach_port_t port = 0;
    kern_return_t kr = bootstrap_look_up(bootstrap_port, "com.apple.metadata.mds", &port);
    if (kr == 0 && port != 0) {
        (void)mach_port_deallocate(mach_task_self_, port);
        return 1;
    }
    return 0;
}

static void signal_software_map_ready(id self, const char *sem_ivar_name) {
    Class cls = object_getClass(self);
    if (!cls) return;

    Ivar ivApps = class_getInstanceVariable(cls, "_applications");
    if (ivApps) {
        ptrdiff_t off = ivar_getOffset(ivApps);
        id *appsPtr = (id *)((char *)self + off);
        if (*appsPtr == (id)0) {
            Class dictCls = objc_getClass("NSMutableDictionary");
            if (dictCls) {
                id d = ((id (*)(id, SEL))objc_msgSend)(
                    ((id (*)(id, SEL))objc_msgSend)((id)dictCls, sel_registerName("alloc")),
                    sel_registerName("init"));
                *appsPtr = d;
            }
        }
    }

    Ivar ivLoaded = class_getInstanceVariable(cls, "_isLoaded");
    int was_loaded = 0;
    if (ivLoaded) {
        unsigned char *loadedPtr = (unsigned char *)self + ivar_getOffset(ivLoaded);
        was_loaded = (*loadedPtr != 0);
        *loadedPtr = 1;
    }

    if (!was_loaded) {
        Ivar ivSem = class_getInstanceVariable(cls, sem_ivar_name);
        if (ivSem) {
            dispatch_semaphore_t sem = *(dispatch_semaphore_t *)((char *)self + ivar_getOffset(ivSem));
            if (sem) {
                (void)dispatch_semaphore_signal(sem);
            }
        }
    }
}

static IMP g_orig_ck_start = (IMP)0;
static IMP g_orig_is_start = (IMP)0;

static void ofc_ck_start_mdquery(id self, SEL _cmd) {
    if (is_mds_available() && g_orig_ck_start) {
        ((void (*)(id, SEL))g_orig_ck_start)(self, _cmd);
        return;
    }
    log_err("[OFC-APPSTORE] mds offline; signaling CKSoftwareMap _mdSemaphore ready\n");
    signal_software_map_ready(self, "_mdSemaphore");
}

static void ofc_is_start_mdquery(id self, SEL _cmd) {
    if (is_mds_available() && g_orig_is_start) {
        ((void (*)(id, SEL))g_orig_is_start)(self, _cmd);
        return;
    }
    log_err("[OFC-APPSTORE] mds offline; signaling ISSoftwareMap _loadSemaphore ready\n");
    signal_software_map_ready(self, "_loadSemaphore");
}

static int g_hooked_ck = 0;
static int g_hooked_is = 0;

static void ofc_try_hook_software_maps(void) {
    SEL startSel = sel_registerName("_startMDQuery");

    if (!g_hooked_ck) {
        Class ckCls = objc_getClass("CKSoftwareMap");
        if (ckCls) {
            Method m = class_getInstanceMethod(ckCls, startSel);
            if (m) {
                g_orig_ck_start = method_setImplementation(m, (IMP)ofc_ck_start_mdquery);
                g_hooked_ck = 1;
                log_err("[OFC-APPSTORE] hooked -[CKSoftwareMap _startMDQuery]\n");
            }
        }
    }

    if (!g_hooked_is) {
        Class isCls = objc_getClass("ISSoftwareMap");
        if (isCls) {
            Method m = class_getInstanceMethod(isCls, startSel);
            if (m) {
                g_orig_is_start = method_setImplementation(m, (IMP)ofc_is_start_mdquery);
                g_hooked_is = 1;
                log_err("[OFC-APPSTORE] hooked -[ISSoftwareMap _startMDQuery]\n");
            }
        }
    }
}

static void ofc_mdfix_on_image(const void *mh, long slide) {
    (void)mh;
    (void)slide;
    if (!g_hooked_ck || !g_hooked_is) {
        ofc_try_hook_software_maps();
    }
}

__attribute__((constructor))
static void ofc_commerce_mdfix_init(void) {
    static int installed = 0;
    if (installed) return;
    installed = 1;

    ofc_try_hook_software_maps();
    if (!g_hooked_ck || !g_hooked_is) {
        _dyld_register_func_for_add_image(ofc_mdfix_on_image);
    }
}
