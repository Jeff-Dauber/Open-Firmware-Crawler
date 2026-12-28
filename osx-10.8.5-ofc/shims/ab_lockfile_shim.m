/*
 * ab_lockfile_shim.m — Minimal PPC32 ObjC1 runtime shim for Mac OS X 10.8.5-OFC1.
 *
 * Fixes SharingPref's crash in addIdentities: calling
 *   -[ABUserDefaults addressBookLockFile]
 * when AddressBook.framework only exposes addressBookLockFile on ABAddressBook.
 *
 * Loaded ONLY scoped to System Preferences or probes (NOT via /etc/launchd.conf!).
 *
 * Build (PPC32, MacOSX10.5.sdk):
 *   powerpc-apple-darwin10-gcc -isysroot <MacOSX10.5.sdk> \
 *     -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 -O2 -Wall \
 *     -dynamiclib -framework Foundation -framework AddressBook \
 *     -install_name /usr/local/ofc/ab_lockfile_shim.dylib \
 *     -o ab_lockfile_shim.dylib ab_lockfile_shim.m
 */

#import <Foundation/Foundation.h>
#import <objc/runtime.h>

static NSString *ofc_ab_lockfile_impl(id self, SEL _cmd) {
    Class abClass = NSClassFromString(@"ABAddressBook");
    if (abClass != Nil) {
        SEL sharedSel = @selector(sharedAddressBook);
        SEL lockSel = @selector(addressBookLockFile);
        if ([abClass respondsToSelector:sharedSel]) {
            id shared = [abClass performSelector:sharedSel];
            if (shared != nil && [shared respondsToSelector:lockSel]) {
                id lockPath = [shared performSelector:lockSel];
                if ([lockPath isKindOfClass:[NSString class]] && [(NSString *)lockPath length] > 0) {
                    return (NSString *)lockPath;
                }
            }
        }
        if ([abClass respondsToSelector:lockSel]) {
            id lockPath = [abClass performSelector:lockSel];
            if ([lockPath isKindOfClass:[NSString class]] && [(NSString *)lockPath length] > 0) {
                return (NSString *)lockPath;
            }
        }
    }
    return [NSHomeDirectory() stringByAppendingPathComponent:
            @"Library/Application Support/AddressBook/.AddressBook.lock"];
}

@interface OFCABLockFileShimLoader : NSObject
@end

@implementation OFCABLockFileShimLoader

+ (void)load {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    Class cls = objc_getClass("ABUserDefaults");
    if (cls != Nil) {
        SEL sel = @selector(addressBookLockFile);
        if (!class_getInstanceMethod(cls, sel)) {
            class_addMethod(cls, sel, (IMP)ofc_ab_lockfile_impl, "@@:");
        }
        Class meta = object_getClass(cls);
        if (meta != Nil && !class_getClassMethod(cls, sel)) {
            class_addMethod(meta, sel, (IMP)ofc_ab_lockfile_impl, "@@:");
        }
    }
    [pool release];
}

@end
