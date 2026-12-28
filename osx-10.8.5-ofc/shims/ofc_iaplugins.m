/*
 * ofc_iaplugins.m -- Native PPC32 dual-mode GC (-fobjc-gc) InternetAccounts plugins
 * for OS X 10.8.5 PowerPC (Mail, AddressBook, Notes).
 *
 * Root cause fixed:
 *   On ML-PPC 10.8.5-OFC2, /System/Library/InternetAccounts/ ships only
 *   Calendar.iaplugin (ppc) and iCloud.iaplugin (ppc). Mail.iaplugin,
 *   AddressBook.iaplugin, and Notes.iaplugin exist only as x86_64 bundles under
 *   /usr/libexec/reroute/root64/, so PPC System Preferences logs:
 *     "IAPluginManager couldn't create bundle from path: .../Mail.iaplugin"
 *     "IAPluginManager couldn't create bundle from path: .../AddressBook.iaplugin"
 *     "IAPluginManager couldn't create bundle from path: .../Notes.iaplugin"
 *
 *   Moreover, root Message.framework is 10.5.8 (3.6/936) rather than 10.8 (1510),
 *   and Notes.framework is x86_64-only. These clean PPC32 bundles carry
 *   __OBJC,__image_info = 0x00000002 (OBJC_IMAGE_SUPPORTS_GC), inherit cleanly
 *   from IADataPlugin, resolve provider/service constants dynamically via dlsym,
 *   and enumerate existing local Mail/Contacts accounts read-only.
 */
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <dlfcn.h>

@interface IAProvider : NSObject
- (id)initWithProviderType:(NSString *)type;
- (void)setServiceTypesProvided:(NSArray *)services;
@end

@interface IADataPlugin : NSObject
- (id)initWithBundle:(NSBundle *)bundle;
- (void)setProvider:(IAProvider *)provider;
- (IAProvider *)provider;
- (NSArray *)accountUIDs;
- (NSDictionary *)settingsForAccountUID:(NSString *)uid;
- (void)pluginDidLoad;
@end

static NSString *ofc_sym_nsstring(const char *sym_name, NSString *fallback) {
    void *ptr = dlsym(RTLD_DEFAULT, sym_name);
    if (ptr != NULL) {
        NSString *val = *(NSString **)ptr;
        if (val != nil && [val isKindOfClass:[NSString class]]) {
            return val;
        }
    }
    return fallback;
}

static void ofc_register_provider(id self, NSString *providerType, NSArray *services) {
    Class provCls = objc_getClass("IAProvider");
    if (provCls == Nil) {
        return;
    }
    id prov = ((id (*)(id, SEL, id))objc_msgSend)(
        ((id (*)(id, SEL))objc_msgSend)((id)provCls, sel_registerName("alloc")),
        sel_registerName("initWithProviderType:"),
        providerType
    );
    if (prov != nil) {
        ((void (*)(id, SEL, id))objc_msgSend)(prov, sel_registerName("setServiceTypesProvided:"), services);
        [self setProvider:prov];
        [prov release];
    }
}

#if defined(IA_TARGET_MAIL)

@interface MailIAPlugin : IADataPlugin
@end

@implementation MailIAPlugin

- (id)initWithBundle:(NSBundle *)bundle {
    self = [super initWithBundle:bundle];
    if (self != nil) {
        NSString *provType = ofc_sym_nsstring("kIAProviderMail", @"com.apple.mail");
        NSMutableArray *svcs = [NSMutableArray array];
        [svcs addObject:ofc_sym_nsstring("kIAServiceIMAP", @"com.apple.mail.imap")];
        [svcs addObject:ofc_sym_nsstring("kIAServicePOP", @"com.apple.mail.pop")];
        [svcs addObject:ofc_sym_nsstring("kIAServiceExchangeMail", @"com.apple.mail.exchange")];
        ofc_register_provider(self, provType, svcs);
    }
    return self;
}

- (NSArray *)_loadMailAccountDicts {
    NSString *home = NSHomeDirectory();
    if (home == nil) return [NSArray array];
    NSString *v2Path = [home stringByAppendingPathComponent:@"Library/Mail/V2/MailData/Accounts.plist"];
    NSDictionary *d = [NSDictionary dictionaryWithContentsOfFile:v2Path];
    if (d != nil) {
        NSArray *arr = [d objectForKey:@"MailAccounts"];
        if ([arr isKindOfClass:[NSArray class]]) return arr;
    }
    NSString *prefPath = [home stringByAppendingPathComponent:@"Library/Preferences/com.apple.mail.plist"];
    NSDictionary *pd = [NSDictionary dictionaryWithContentsOfFile:prefPath];
    if (pd != nil) {
        NSArray *arr = [pd objectForKey:@"MailAccounts"];
        if ([arr isKindOfClass:[NSArray class]]) return arr;
    }
    return [NSArray array];
}

- (NSArray *)accountUIDs {
    NSArray *accts = [self _loadMailAccountDicts];
    NSMutableArray *uids = [NSMutableArray array];
    NSUInteger i, n = [accts count];
    for (i = 0; i < n; i++) {
        id item = [accts objectAtIndex:i];
        if (![item isKindOfClass:[NSDictionary class]]) continue;
        NSString *uid = [item objectForKey:@"UniqueId"];
        if (uid == nil) uid = [item objectForKey:@"AccountID"];
        if ([uid isKindOfClass:[NSString class]] && [uid length] > 0) {
            [uids addObject:uid];
        }
    }
    return uids;
}

- (NSDictionary *)settingsForAccountUID:(NSString *)uid {
    if (uid == nil) return nil;
    NSArray *accts = [self _loadMailAccountDicts];
    NSUInteger i, n = [accts count];
    for (i = 0; i < n; i++) {
        id item = [accts objectAtIndex:i];
        if (![item isKindOfClass:[NSDictionary class]]) continue;
        NSString *cand = [item objectForKey:@"UniqueId"];
        if (cand == nil) cand = [item objectForKey:@"AccountID"];
        if ([cand isKindOfClass:[NSString class]] && [cand isEqualToString:uid]) {
            NSMutableDictionary *out = [NSMutableDictionary dictionary];
            NSString *desc = [item objectForKey:@"AccountName"];
            if (desc != nil) [out setObject:desc forKey:ofc_sym_nsstring("IAMailAccountDescriptionKey", @"AccountName")];
            NSString *host = [item objectForKey:@"Hostname"];
            if (host != nil) [out setObject:host forKey:ofc_sym_nsstring("IAMailIncomingMailServerKey", @"Hostname")];
            NSString *user = [item objectForKey:@"Username"];
            if (user != nil) [out setObject:user forKey:ofc_sym_nsstring("IAMailUserNameKey", @"Username")];
            return out;
        }
    }
    return nil;
}

@end

#elif defined(IA_TARGET_AB)

@interface AddressBookIAPlugin : IADataPlugin
@end

@implementation AddressBookIAPlugin

- (id)initWithBundle:(NSBundle *)bundle {
    self = [super initWithBundle:bundle];
    if (self != nil) {
        NSString *provType = ofc_sym_nsstring("kCSInternetAccountProviderAddressBook", @"com.apple.addressbook");
        NSMutableArray *svcs = [NSMutableArray array];
        [svcs addObject:ofc_sym_nsstring("kIAServiceCardDAV", @"com.apple.addressbook.carddav")];
        [svcs addObject:ofc_sym_nsstring("kIAServiceExchangeContacts", @"com.apple.addressbook.exchange")];
        [svcs addObject:ofc_sym_nsstring("kIAServiceLDAP", @"com.apple.addressbook.ldap")];
        ofc_register_provider(self, provType, svcs);
    }
    return self;
}

- (NSArray *)accountUIDs {
    Class repoCls = objc_getClass("ABAccountRepository");
    if (repoCls != Nil && [repoCls respondsToSelector:sel_registerName("sharedRepository")]) {
        id repo = ((id (*)(id, SEL))objc_msgSend)((id)repoCls, sel_registerName("sharedRepository"));
        if (repo != nil && [repo respondsToSelector:sel_registerName("allAccounts")]) {
            id all = ((id (*)(id, SEL))objc_msgSend)(repo, sel_registerName("allAccounts"));
            if ([all isKindOfClass:[NSArray class]]) {
                NSMutableArray *uids = [NSMutableArray array];
                NSUInteger i, n = [all count];
                for (i = 0; i < n; i++) {
                    id acct = [all objectAtIndex:i];
                    if ([acct respondsToSelector:sel_registerName("identifier")]) {
                        id aid = ((id (*)(id, SEL))objc_msgSend)(acct, sel_registerName("identifier"));
                        if ([aid isKindOfClass:[NSString class]] && [aid length] > 0) {
                            [uids addObject:aid];
                        }
                    }
                }
                return uids;
            }
        }
    }
    return [NSArray array];
}

@end

#elif defined(IA_TARGET_NOTES)

@interface NotesIAPlugin : IADataPlugin
@end

@implementation NotesIAPlugin

- (id)initWithBundle:(NSBundle *)bundle {
    self = [super initWithBundle:bundle];
    if (self != nil) {
        NSString *provType = ofc_sym_nsstring("kIAProviderNotes", @"com.apple.Notes");
        NSMutableArray *svcs = [NSMutableArray array];
        [svcs addObject:ofc_sym_nsstring("kIAServiceIMAP", @"com.apple.mail.imap")];
        [svcs addObject:ofc_sym_nsstring("kIAServiceExchangeNotes", @"com.apple.notes.exchange")];
        ofc_register_provider(self, provType, svcs);
    }
    return self;
}

- (NSArray *)accountUIDs {
    return [NSArray array];
}

@end

#else
#error "Define one of IA_TARGET_MAIL, IA_TARGET_AB, IA_TARGET_NOTES"
#endif
