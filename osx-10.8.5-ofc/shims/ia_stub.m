/*
 * ia_stub.m -- Link-time stub dylib for cross-compiling PPC32 .iaplugin bundles
 * against OS X 10.8.5 InternetAccounts.framework (ObjC1, -fobjc-gc dual-mode).
 *
 * Used strictly inside /tmp during WSL2 linking so the resulting MH_BUNDLEs
 * record a clean two-level Mach-O reference to:
 *   /System/Library/PrivateFrameworks/InternetAccounts.framework/Versions/A/InternetAccounts
 * Zero /tmp or /root paths are ever embedded in the shipped bundles.
 */
#import <Foundation/Foundation.h>

@interface IAProvider : NSObject
- (id)initWithProviderType:(NSString *)type;
- (void)setServiceTypesProvided:(NSArray *)services;
@end

@implementation IAProvider
- (id)initWithProviderType:(NSString *)type { (void)type; return [super init]; }
- (void)setServiceTypesProvided:(NSArray *)services { (void)services; }
@end

@interface IADataPlugin : NSObject {
    NSBundle *_bundle;
    IAProvider *_provider;
    id _delegate;
}
- (id)initWithBundle:(NSBundle *)bundle;
- (void)setProvider:(IAProvider *)provider;
- (IAProvider *)provider;
- (NSArray *)accountUIDs;
- (NSDictionary *)settingsForAccountUID:(NSString *)uid;
- (void)pluginDidLoad;
@end

@implementation IADataPlugin
- (id)initWithBundle:(NSBundle *)bundle { _bundle = bundle; return [super init]; }
- (void)setProvider:(IAProvider *)provider { _provider = provider; }
- (IAProvider *)provider { return _provider; }
- (NSArray *)accountUIDs { return [NSArray array]; }
- (NSDictionary *)settingsForAccountUID:(NSString *)uid { (void)uid; return nil; }
- (void)pluginDidLoad {}
@end
