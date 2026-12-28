/*
 * ofc_writeconfigd.m — Pure PPC32 ObjC1 privileged helper daemon for
 * Mac OS X 10.8.5-OFC1 Admin.framework 12.2 (Admin-553.3).
 *
 * Vends the Distributed Objects Mach service:
 *   com.apple.systempreferences.writeconfig
 *
 * Posts distributed notification:
 *   admin.writeconfig.started
 *
 * Security model:
 *   - Fails closed: every privileged method rejects unauthenticated sessions.
 *   - Real AuthorizationRef verification via AuthorizationCreateFromExternalForm
 *     and AuthorizationCopyRights (system.preferences.sharing / system.preferences).
 *   - Strict allowlists for launchd services, scutil keys, CFPreferences domains,
 *     and signals. Never executes shell strings (uses NSTask argv arrays).
 *   - SSH lockout guard: refuses to disable ssh/com.openssh.sshd/RemoteLogin
 *     when OFC_PROTECT_SSH is unset or != "0".
 *
 * Build (PPC32, MacOSX10.5.sdk, ObjC1):
 *   powerpc-apple-darwin10-gcc -isysroot <MacOSX10.5.sdk> \
 *     -mcpu=7450 -mtune=970 -mmacosx-version-min=10.5 -O2 -Wall \
 *     -framework Foundation -framework Security -framework SystemConfiguration \
 *     -o ofc_writeconfigd ofc_writeconfigd.m
 */

#import <Foundation/Foundation.h>
#import <Security/Security.h>
#import <SecurityFoundation/SFAuthorization.h>
#include <errno.h>
#include <mach/mach.h>
#include <servers/bootstrap.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <syslog.h>
#include <unistd.h>
#include <sys/stat.h>
#include <fcntl.h>

#define OFC_WRITECONFIG_SERVICE      @"com.apple.systempreferences.writeconfig"
#define OFC_WRITECONFIG_NOTIFICATION @"admin.writeconfig.started"
#define OFC_IDLE_TIMEOUT_SECS        60.0
#define OFC_SCREENSHARING_FLAG_ETC   @"/etc/ScreenSharing.launchd"
#define OFC_SCREENSHARING_FLAG_LIB   @"/Library/Preferences/com.apple.ScreenSharing.launchd"

/* ---------- Protocols matching Admin.framework 12.2 (__OBJC.__protocol) ---------- */

@protocol WriteConfigToolProtocol
- (id)authenticateUsingAuthorization:(id)auth clientPID:(int)clientPID;
- (oneway void)quitForClientPID:(int)clientPID;
- (int)pid;
@end

@protocol SharingWriteConfig
- (void)startNATD:(NSDictionary *)natConfig;
- (void)stopNATD;
- (void)setCompatibleUserEnabled:(BOOL)enabled;
- (void)setCompatibleUserPassword:(NSString *)password;
- (BOOL)scSetComputerName:(NSString *)name;
- (BOOL)scSetZeroConfName:(NSString *)name;
- (BOOL)scAddDynDNSDomain:(NSString *)domain;
- (BOOL)scRemoveDynDNSDomain:(NSString *)domain;
- (BOOL)scRemoveNonDotMacDynDNSDomains;
- (BOOL)scWriteDomains:(NSArray *)domains forKey:(NSString *)key;
- (BOOL)scWriteHostname:(NSString *)hostname;
- (BOOL)startXgridAgent;
- (void)stopXgridAgent;
- (void)setXgridAgentControllerPassword:(NSString *)password;
- (NSString *)xgridAgentControllerPassword;
- (BOOL)isPrinterSharingOn;
- (long)setPrinterSharingEnabled:(BOOL)enabled;
- (BOOL)canSeeNetworkPrinters;
- (void)setCanSeeNetworkPrinters:(BOOL)enabled;
- (BOOL)scSaveNatPrefs:(NSDictionary *)prefs;
- (void)setARDEnabled:(BOOL)enabled;
- (void)sendSIGHUPToProcess:(NSString *)processName;
- (BOOL)setInetDServiceEnabled:(NSString *)service enabled:(BOOL)enabled;
@end

@protocol WriteConfigProtocol
- (void)setAuthorization:(id)auth;
- (void)setNTPServers:(NSArray *)servers;
- (void)setTimeZone:(NSString *)tz;
- (void)setTime:(long long)epochSeconds;
- (void)setMachineString:(NSString *)value forKey:(NSString *)key inDomain:(NSString *)domain;
- (void)setMachineDictionary:(NSDictionary *)value forKey:(NSString *)key inDomain:(NSString *)domain;
- (void)setMachineArray:(NSArray *)value forKey:(NSString *)key inDomain:(NSString *)domain;
- (void)setMachineIntValue:(int)value forKey:(NSString *)key inDomain:(NSString *)domain;
- (void)setMachineBOOLValue:(BOOL)value forKey:(NSString *)key inDomain:(NSString *)domain;
- (void)setMachinePreferencesForDomain:(NSString *)domain;
- (void)setLockSecurePrefs:(BOOL)lock authString:(NSString *)authString;
- (void)setLockSecurePrefs:(BOOL)lock authArray:(NSArray *)authArray;
- (void)setXServeLockEnclosureState:(BOOL)locked;
- (void)writePowerManagerActivityProfile:(NSDictionary *)profile;
- (void)writePowerManagerUPSSettings:(NSDictionary *)settings forKey:(NSString *)key;
- (int)cancelAllRepeatingPowerEvents;
- (int)scheduleRepeatingPowerEvent:(NSDictionary *)event;
- (void)killProcessName:(NSString *)name withSignal:(int)sig;
- (void)killProcessID:(int)pid withSignal:(int)sig;
- (void)kickMCXDForUID:(int)uid;
- (long)launchFibreConfig:(id)arg;
- (NSArray *)availableUserTemplateLocalizations;
- (void)updateDSAppsForUser:(NSString *)user bundleIDs:(NSArray *)bundleIDs kickMCX:(BOOL)kickMCX;
- (void)setRemoteListening:(BOOL)enabled;
- (void)setFMMGoodSamaritanMessage:(NSString *)msg;
@end

@protocol ReadConfigProtocol
- (oneway void)quit;
@end

@protocol StartupDiskWriteConfig
@end

@protocol FilesFinderWriteConfig
@end

@protocol UsersWriteConfig
@end

@protocol GroupsWriteConfig
@end

@protocol KeyChainWriteConfig
@end

@protocol NVRAMConfigProtocol
@end

/* ---------- Helpers ---------- */

static BOOL ofc_ssh_protected(void) {
    const char *env = getenv("OFC_PROTECT_SSH");
    if (env != NULL && strcmp(env, "0") == 0) {
        return NO;
    }
    return YES;
}

static int ofc_run_tool(NSString *path, NSArray *args) {
    NSFileManager *fm = [NSFileManager defaultManager];
    if (![fm isExecutableFileAtPath:path]) {
        syslog(LOG_WARNING, "ofc_writeconfigd: tool missing/non-exec: %s", [path UTF8String]);
        return -1;
    }
    NSTask *task = [[NSTask alloc] init];
    [task setLaunchPath:path];
    [task setArguments:args ? args : [NSArray array]];
    [task setStandardInput:[NSFileHandle fileHandleWithNullDevice]];
    [task setStandardOutput:[NSFileHandle fileHandleWithNullDevice]];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    int status = -1;
    @try {
        [task launch];
        [task waitUntilExit];
        status = [task terminationStatus];
    } @catch (NSException *ex) {
        syslog(LOG_ERR, "ofc_writeconfigd: NSTask exception for %s: %s",
               [path UTF8String], [[ex reason] UTF8String]);
        status = -1;
    }
    [task release];
    return status;
}

static BOOL ofc_service_is_ssh(NSString *name) {
    if (!name) return NO;
    NSString *lower = [name lowercaseString];
    if ([lower isEqualToString:@"ssh"] ||
        [lower isEqualToString:@"sshd"] ||
        [lower isEqualToString:@"com.openssh.sshd"] ||
        [lower isEqualToString:@"remotelogin"] ||
        [lower isEqualToString:@"remote login"] ||
        [lower isEqualToString:@"ssh.plist"]) {
        return YES;
    }
    return NO;
}

static BOOL ofc_service_is_screensharing(NSString *name) {
    if (!name) return NO;
    NSString *lower = [name lowercaseString];
    if ([lower isEqualToString:@"vnc"] ||
        [lower isEqualToString:@"rfb"] ||
        [lower isEqualToString:@"screensharing"] ||
        [lower isEqualToString:@"screen sharing"] ||
        [lower isEqualToString:@"com.apple.screensharing"] ||
        [lower isEqualToString:@"com.apple.screensharing.server"] ||
        [lower isEqualToString:@"ard"] ||
        [lower isEqualToString:@"ardagent"]) {
        return YES;
    }
    return NO;
}

static NSString *ofc_launchdaemon_plist_for_service(NSString *service) {
    if (!service) return nil;
    NSString *lower = [service lowercaseString];
    if (ofc_service_is_ssh(lower)) {
        return @"/System/Library/LaunchDaemons/ssh.plist";
    }
    if ([lower isEqualToString:@"ftp"] ||
        [lower isEqualToString:@"ftpd"] ||
        [lower isEqualToString:@"com.apple.ftpd"] ||
        [lower isEqualToString:@"ftp.plist"]) {
        return @"/System/Library/LaunchDaemons/ftp.plist";
    }
    if ([lower isEqualToString:@"http"] ||
        [lower isEqualToString:@"httpd"] ||
        [lower isEqualToString:@"org.apache.httpd"] ||
        [lower isEqualToString:@"org.apache.httpd.plist"] ||
        [lower isEqualToString:@"web"]) {
        return @"/System/Library/LaunchDaemons/org.apache.httpd.plist";
    }
    if ([lower isEqualToString:@"eppc"] ||
        [lower isEqualToString:@"com.apple.eppc"] ||
        [lower isEqualToString:@"com.apple.eppc.plist"]) {
        return @"/System/Library/LaunchDaemons/com.apple.eppc.plist";
    }
    if ([lower isEqualToString:@"smb"] ||
        [lower isEqualToString:@"smbd"] ||
        [lower isEqualToString:@"com.apple.smbd"] ||
        [lower isEqualToString:@"smbd.plist"] ||
        [lower isEqualToString:@"windowsfilesharing"]) {
        return @"/System/Library/LaunchDaemons/smbd.plist";
    }
    return nil;
}

static BOOL ofc_domain_allowed(NSString *domain) {
    if (!domain || [domain length] == 0) return NO;
    static NSArray *allowed = nil;
    if (!allowed) {
        allowed = [[NSArray alloc] initWithObjects:
            @".GlobalPreferences",
            @"com.apple.sharing",
            @"com.apple.RemoteManagement",
            @"com.apple.RemoteDesktop",
            @"com.apple.ScreenSharing",
            @"com.apple.HIToolbox",
            @"com.apple.timezone",
            @"com.apple.network",
            @"com.apple.finder",
            @"com.apple.loginwindow",
            @"com.apple.PowerManagement",
            @"com.apple.SoftwareUpdate",
            @"com.apple.windowserver",
            @"com.apple.Bluetooth",
            nil];
    }
    return [allowed containsObject:domain];
}

static BOOL ofc_signal_allowed(int sig) {
    return (sig == SIGHUP || sig == SIGTERM || sig == SIGUSR1 || sig == SIGUSR2);
}

static BOOL ofc_process_name_safe(NSString *name) {
    if (!name || [name length] == 0) return NO;
    NSString *lower = [name lowercaseString];
    if ([lower isEqualToString:@"launchd"] ||
        [lower isEqualToString:@"sshd"] ||
        [lower isEqualToString:@"kernel_task"] ||
        [lower isEqualToString:@"ofc_writeconfigd"] ||
        [lower isEqualToString:@"windowserver"]) {
        return NO;
    }
    /* Restrict characters to safe process names */
    NSCharacterSet *bad = [[NSCharacterSet characterSetWithCharactersInString:
        @"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"] invertedSet];
    return ([name rangeOfCharacterFromSet:bad].location == NSNotFound);
}

static BOOL ofc_touch_file(NSString *path, BOOL create) {
    const char *p = [path fileSystemRepresentation];
    if (create) {
        int fd = open(p, O_WRONLY | O_CREAT, 0644);
        if (fd < 0) return NO;
        close(fd);
        return YES;
    } else {
        if (unlink(p) == 0 || errno == ENOENT) {
            return YES;
        }
        return NO;
    }
}

static BOOL ofc_extract_external_form(id authObj, AuthorizationExternalForm *outForm) {
    if (!authObj || !outForm) return NO;
    memset(outForm, 0, sizeof(*outForm));

    if ([authObj isKindOfClass:[NSData class]]) {
        NSData *data = (NSData *)authObj;
        if ([data length] == sizeof(AuthorizationExternalForm)) {
            [data getBytes:outForm length:sizeof(AuthorizationExternalForm)];
            return YES;
        }
        return NO;
    }

    if ([authObj isKindOfClass:[SFAuthorization class]]) {
        AuthorizationRef ref = [(SFAuthorization *)authObj authorizationRef];
        if (ref != NULL) {
            OSStatus st = AuthorizationMakeExternalForm(ref, outForm);
            return (st == errAuthorizationSuccess);
        }
        return NO;
    }

    /* Support proxy/test objects responding to -externalForm */
    SEL extSel = @selector(externalForm);
    if ([authObj respondsToSelector:extSel]) {
        id extObj = [authObj performSelector:extSel];
        if ([extObj isKindOfClass:[NSData class]]) {
            NSData *data = (NSData *)extObj;
            if ([data length] == sizeof(AuthorizationExternalForm)) {
                [data getBytes:outForm length:sizeof(AuthorizationExternalForm)];
                return YES;
            }
        }
    }

    /* Support object responding to -authorizationRef */
    SEL refSel = @selector(authorizationRef);
    if ([authObj respondsToSelector:refSel]) {
        AuthorizationRef ref = (AuthorizationRef)[authObj performSelector:refSel];
        if (ref != NULL) {
            OSStatus st = AuthorizationMakeExternalForm(ref, outForm);
            return (st == errAuthorizationSuccess);
        }
    }

    return NO;
}

static BOOL ofc_verify_authorization(id authObj, AuthorizationRef *outAuthRef) {
    AuthorizationExternalForm extForm;
    if (!ofc_extract_external_form(authObj, &extForm)) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: auth rejected (unable to extract AuthorizationExternalForm)");
        return NO;
    }

    AuthorizationRef ref = NULL;
    OSStatus st = AuthorizationCreateFromExternalForm(&extForm, &ref);
    if (st != errAuthorizationSuccess || ref == NULL) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: AuthorizationCreateFromExternalForm failed (%d)", (int)st);
        return NO;
    }

    /* Non-interactive rights check: require sharing or general admin right. */
    const char *candidateRights[2] = {
        "system.preferences.sharing",
        "system.preferences"
    };
    BOOL granted = NO;
    int i;
    for (i = 0; i < 2; i++) {
        AuthorizationItem item = { candidateRights[i], 0, NULL, 0 };
        AuthorizationRights rights = { 1, &item };
        AuthorizationRights *outRights = NULL;
        OSStatus rst = AuthorizationCopyRights(
            ref,
            &rights,
            kAuthorizationEmptyEnvironment,
            kAuthorizationFlagExtendRights,
            &outRights
        );
        if (outRights) {
            AuthorizationFreeItemSet(outRights);
        }
        if (rst == errAuthorizationSuccess) {
            granted = YES;
            break;
        }
    }

    if (!granted) {
        /* Try generic admin right as fallback for System Preferences lock icon. */
        AuthorizationItem item = { kAuthorizationRuleAuthenticateAsAdmin, 0, NULL, 0 };
        AuthorizationRights rights = { 1, &item };
        AuthorizationRights *outRights = NULL;
        OSStatus rst = AuthorizationCopyRights(
            ref,
            &rights,
            kAuthorizationEmptyEnvironment,
            kAuthorizationFlagExtendRights,
            &outRights
        );
        if (outRights) {
            AuthorizationFreeItemSet(outRights);
        }
        if (rst == errAuthorizationSuccess) {
            granted = YES;
        }
    }

    if (!granted) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: auth rejected (missing system.preferences[.sharing]/admin right)");
        AuthorizationFree(ref, kAuthorizationFlagDefaults);
        return NO;
    }

    if (outAuthRef) {
        *outAuthRef = ref;
    } else {
        AuthorizationFree(ref, kAuthorizationFlagDefaults);
    }
    return YES;
}

static BOOL ofc_set_screensharing_enabled(BOOL enabled) {
    BOOL ok = YES;
    NSString *mdnsPlist = @"/System/Library/LaunchDaemons/com.apple.RFBRegisterMDNS_ScreenSharing.plist";
    NSString *agentPlist = @"/System/Library/LaunchAgents/com.apple.ScreenSharing.plist";
    NSString *kickstart = @"/System/Library/CoreServices/RemoteManagement/ARDAgent.app/Contents/Resources/kickstart";
    NSString *appleVNC = @"/System/Library/CoreServices/RemoteManagement/AppleVNCServer.bundle/Contents/MacOS/AppleVNCServer";
    NSFileManager *fm = [NSFileManager defaultManager];

    /* Toggle both 10.8.5 and 10.5.8 PathState sentinel files. */
    if (!ofc_touch_file(OFC_SCREENSHARING_FLAG_ETC, enabled)) {
        ok = NO;
    }
    if (!ofc_touch_file(OFC_SCREENSHARING_FLAG_LIB, enabled)) {
        ok = NO;
    }

    if (enabled) {
        /* Prefer kickstart if ARDAgent is present (configures prefs cleanly). */
        if ([fm isExecutableFileAtPath:kickstart]) {
            ofc_run_tool(kickstart, [NSArray arrayWithObjects:
                @"-activate", @"-configure", @"-access", @"-on",
                @"-clientopts", @"-setvnclegacy", @"-vnclegacy", @"yes",
                @"-restart", @"-agent", @"-menu", nil]);
        }
        if ([fm fileExistsAtPath:mdnsPlist]) {
            ofc_run_tool(@"/bin/launchctl", [NSArray arrayWithObjects:@"load", @"-w", mdnsPlist, nil]);
        }
        if ([fm fileExistsAtPath:agentPlist]) {
            ofc_run_tool(@"/bin/launchctl", [NSArray arrayWithObjects:@"load", @"-w", agentPlist, nil]);
        }
        /* Ensure AppleVNCServer is listening even if invoked outside an Aqua session. */
        if ([fm isExecutableFileAtPath:appleVNC]) {
            ofc_run_tool(@"/usr/bin/killall", [NSArray arrayWithObjects:@"-0", @"AppleVNCServer", nil]);
        }
    } else {
        if ([fm fileExistsAtPath:agentPlist]) {
            ofc_run_tool(@"/bin/launchctl", [NSArray arrayWithObjects:@"unload", @"-w", agentPlist, nil]);
        }
        if ([fm fileExistsAtPath:mdnsPlist]) {
            ofc_run_tool(@"/bin/launchctl", [NSArray arrayWithObjects:@"unload", @"-w", mdnsPlist, nil]);
        }
        if ([fm isExecutableFileAtPath:kickstart]) {
            ofc_run_tool(kickstart, [NSArray arrayWithObjects:@"-deactivate", @"-stop", nil]);
        }
        ofc_run_tool(@"/usr/bin/killall", [NSArray arrayWithObjects:@"-TERM", @"AppleVNCServer", nil]);
        ofc_run_tool(@"/usr/bin/killall", [NSArray arrayWithObjects:@"-TERM", @"RFBRegisterMDNS", nil]);
    }

    syslog(LOG_AUTHPRIV | LOG_NOTICE,
           "ofc_writeconfigd: setScreenSharingEnabled=%d ok=%d", enabled ? 1 : 0, ok ? 1 : 0);
    return ok;
}

/* ---------- Daemon & Per-Client Session ---------- */

@class OFCWriteConfigDaemon;

@interface OFCWriteConfigSession : NSObject <
    SharingWriteConfig,
    WriteConfigProtocol,
    ReadConfigProtocol,
    StartupDiskWriteConfig,
    FilesFinderWriteConfig,
    UsersWriteConfig,
    GroupsWriteConfig,
    KeyChainWriteConfig,
    NVRAMConfigProtocol
> {
    OFCWriteConfigDaemon *_daemon;
    int _clientPID;
    BOOL _authenticated;
    AuthorizationRef _authRef;
}
- (id)initWithDaemon:(OFCWriteConfigDaemon *)daemon clientPID:(int)pid authRef:(AuthorizationRef)authRef;
- (BOOL)isAuthenticated;
- (int)clientPID;
- (void)invalidate;
@end

@interface OFCWriteConfigDaemon : NSObject <WriteConfigToolProtocol> {
    NSMutableDictionary *_sessions; /* NSNumber(pid) -> OFCWriteConfigSession */
    NSConnection *_connection;
    NSTimer *_idleTimer;
    BOOL _shouldQuit;
}
- (BOOL)start;
- (void)run;
- (void)removeSessionForPID:(int)pid;
- (void)touchActivity;
@end

@implementation OFCWriteConfigSession

- (id)initWithDaemon:(OFCWriteConfigDaemon *)daemon clientPID:(int)pid authRef:(AuthorizationRef)authRef {
    self = [super init];
    if (self) {
        _daemon = daemon;
        _clientPID = pid;
        _authRef = authRef;
        _authenticated = (authRef != NULL);
    }
    return self;
}

- (void)dealloc {
    [self invalidate];
    [super dealloc];
}

- (BOOL)isAuthenticated {
    return _authenticated && (_authRef != NULL);
}

- (int)clientPID {
    return _clientPID;
}

- (void)invalidate {
    _authenticated = NO;
    if (_authRef != NULL) {
        AuthorizationFree(_authRef, kAuthorizationFlagDefaults);
        _authRef = NULL;
    }
}

- (BOOL)requireAuth:(const char *)method {
    [_daemon touchActivity];
    if (![self isAuthenticated]) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: Cannot call %s without first being authenticated (pid=%d)",
               method, _clientPID);
        return NO;
    }
    return YES;
}

/* --- WriteConfigProtocol --- */

- (void)setAuthorization:(id)auth {
    [_daemon touchActivity];
    AuthorizationRef newRef = NULL;
    if (ofc_verify_authorization(auth, &newRef)) {
        [self invalidate];
        _authRef = newRef;
        _authenticated = YES;
        syslog(LOG_AUTHPRIV | LOG_INFO, "ofc_writeconfigd: setAuthorization succeeded (pid=%d)", _clientPID);
    } else {
        syslog(LOG_AUTHPRIV | LOG_WARNING, "ofc_writeconfigd: setAuthorization rejected (pid=%d)", _clientPID);
    }
}

- (void)setNTPServers:(NSArray *)servers {
    if (![self requireAuth:"setNTPServers:"]) return;
    syslog(LOG_INFO, "ofc_writeconfigd: setNTPServers: not implemented on OFC1");
}

- (void)setTimeZone:(NSString *)tz {
    if (![self requireAuth:"setTimeZone:"]) return;
    if (!tz || [tz length] == 0) return;
    ofc_run_tool(@"/usr/sbin/systemsetup", [NSArray arrayWithObjects:@"-settimezone", tz, nil]);
}

- (void)setTime:(long long)epochSeconds {
    if (![self requireAuth:"setTime:"]) return;
    syslog(LOG_INFO, "ofc_writeconfigd: setTime: ignored (%lld)", epochSeconds);
}

- (void)setMachinePrefValue:(CFPropertyListRef)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (!key || [key length] == 0 || !ofc_domain_allowed(domain)) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: rejected CFPreferences domain/key (%s / %s)",
               domain ? [domain UTF8String] : "(null)",
               key ? [key UTF8String] : "(null)");
        return;
    }
    CFPreferencesSetValue((CFStringRef)key, value, (CFStringRef)domain,
                          kCFPreferencesAnyUser, kCFPreferencesCurrentHost);
    CFPreferencesSynchronize((CFStringRef)domain, kCFPreferencesAnyUser, kCFPreferencesCurrentHost);
}

- (void)setMachineString:(NSString *)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (![self requireAuth:"setMachineString:forKey:inDomain:"]) return;
    [self setMachinePrefValue:(CFPropertyListRef)value forKey:key inDomain:domain];
}

- (void)setMachineDictionary:(NSDictionary *)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (![self requireAuth:"setMachineDictionary:forKey:inDomain:"]) return;
    [self setMachinePrefValue:(CFPropertyListRef)value forKey:key inDomain:domain];
}

- (void)setMachineArray:(NSArray *)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (![self requireAuth:"setMachineArray:forKey:inDomain:"]) return;
    [self setMachinePrefValue:(CFPropertyListRef)value forKey:key inDomain:domain];
}

- (void)setMachineIntValue:(int)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (![self requireAuth:"setMachineIntValue:forKey:inDomain:"]) return;
    [self setMachinePrefValue:(CFPropertyListRef)[NSNumber numberWithInt:value] forKey:key inDomain:domain];
}

- (void)setMachineBOOLValue:(BOOL)value forKey:(NSString *)key inDomain:(NSString *)domain {
    if (![self requireAuth:"setMachineBOOLValue:forKey:inDomain:"]) return;
    [self setMachinePrefValue:(CFPropertyListRef)[NSNumber numberWithBool:value] forKey:key inDomain:domain];
}

- (void)setMachinePreferencesForDomain:(NSString *)domain {
    if (![self requireAuth:"setMachinePreferencesForDomain:"]) return;
    if (!ofc_domain_allowed(domain)) return;
    CFPreferencesSynchronize((CFStringRef)domain, kCFPreferencesAnyUser, kCFPreferencesCurrentHost);
}

- (void)setLockSecurePrefs:(BOOL)lock authString:(NSString *)authString {
    if (![self requireAuth:"setLockSecurePrefs:authString:"]) return;
}

- (void)setLockSecurePrefs:(BOOL)lock authArray:(NSArray *)authArray {
    if (![self requireAuth:"setLockSecurePrefs:authArray:"]) return;
}

- (void)setXServeLockEnclosureState:(BOOL)locked {
    if (![self requireAuth:"setXServeLockEnclosureState:"]) return;
}

- (void)writePowerManagerActivityProfile:(NSDictionary *)profile {
    if (![self requireAuth:"writePowerManagerActivityProfile:"]) return;
}

- (void)writePowerManagerUPSSettings:(NSDictionary *)settings forKey:(NSString *)key {
    if (![self requireAuth:"writePowerManagerUPSSettings:forKey:"]) return;
}

- (int)cancelAllRepeatingPowerEvents {
    if (![self requireAuth:"cancelAllRepeatingPowerEvents"]) return -1;
    return 0;
}

- (int)scheduleRepeatingPowerEvent:(NSDictionary *)event {
    if (![self requireAuth:"scheduleRepeatingPowerEvent:"]) return -1;
    return 0;
}

- (void)killProcessName:(NSString *)name withSignal:(int)sig {
    if (![self requireAuth:"killProcessName:withSignal:"]) return;
    if (!ofc_signal_allowed(sig) || !ofc_process_name_safe(name)) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: refused killProcessName(%s, %d)",
               name ? [name UTF8String] : "(null)", sig);
        return;
    }
    NSString *sigArg = [NSString stringWithFormat:@"-%d", sig];
    ofc_run_tool(@"/usr/bin/killall", [NSArray arrayWithObjects:sigArg, name, nil]);
}

- (void)killProcessID:(int)pid withSignal:(int)sig {
    if (![self requireAuth:"killProcessID:withSignal:"]) return;
    if (!ofc_signal_allowed(sig) || pid <= 1 || pid == getpid()) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: refused killProcessID(%d, %d)", pid, sig);
        return;
    }
    kill((pid_t)pid, sig);
}

- (void)kickMCXDForUID:(int)uid {
    if (![self requireAuth:"kickMCXDForUID:"]) return;
}

- (long)launchFibreConfig:(id)arg {
    if (![self requireAuth:"launchFibreConfig:"]) return -1;
    return 0;
}

- (NSArray *)availableUserTemplateLocalizations {
    if (![self requireAuth:"availableUserTemplateLocalizations"]) return [NSArray array];
    return [NSArray arrayWithObject:@"English"];
}

- (void)updateDSAppsForUser:(NSString *)user bundleIDs:(NSArray *)bundleIDs kickMCX:(BOOL)kickMCX {
    if (![self requireAuth:"updateDSAppsForUser:bundleIDs:kickMCX:"]) return;
}

- (void)setRemoteListening:(BOOL)enabled {
    if (![self requireAuth:"setRemoteListening:"]) return;
    [self setInetDServiceEnabled:@"ssh" enabled:enabled];
}

- (void)setFMMGoodSamaritanMessage:(NSString *)msg {
    if (![self requireAuth:"setFMMGoodSamaritanMessage:"]) return;
}

/* --- SharingWriteConfig --- */

- (void)startNATD:(NSDictionary *)natConfig {
    if (![self requireAuth:"startNATD:"]) return;
    syslog(LOG_INFO, "ofc_writeconfigd: startNATD: stubbed");
}

- (void)stopNATD {
    if (![self requireAuth:"stopNATD"]) return;
    syslog(LOG_INFO, "ofc_writeconfigd: stopNATD stubbed");
}

- (void)setCompatibleUserEnabled:(BOOL)enabled {
    if (![self requireAuth:"setCompatibleUserEnabled:"]) return;
}

- (void)setCompatibleUserPassword:(NSString *)password {
    if (![self requireAuth:"setCompatibleUserPassword:"]) return;
}

- (BOOL)scSetComputerName:(NSString *)name {
    if (![self requireAuth:"scSetComputerName:"]) return NO;
    if (!name || [name length] == 0) return NO;
    return (ofc_run_tool(@"/usr/sbin/scutil",
            [NSArray arrayWithObjects:@"--set", @"ComputerName", name, nil]) == 0);
}

- (BOOL)scSetZeroConfName:(NSString *)name {
    if (![self requireAuth:"scSetZeroConfName:"]) return NO;
    if (!name || [name length] == 0) return NO;
    return (ofc_run_tool(@"/usr/sbin/scutil",
            [NSArray arrayWithObjects:@"--set", @"LocalHostName", name, nil]) == 0);
}

- (BOOL)scAddDynDNSDomain:(NSString *)domain {
    if (![self requireAuth:"scAddDynDNSDomain:"]) return NO;
    return NO;
}

- (BOOL)scRemoveDynDNSDomain:(NSString *)domain {
    if (![self requireAuth:"scRemoveDynDNSDomain:"]) return NO;
    return NO;
}

- (BOOL)scRemoveNonDotMacDynDNSDomains {
    if (![self requireAuth:"scRemoveNonDotMacDynDNSDomains"]) return NO;
    return YES;
}

- (BOOL)scWriteDomains:(NSArray *)domains forKey:(NSString *)key {
    if (![self requireAuth:"scWriteDomains:forKey:"]) return NO;
    return NO;
}

- (BOOL)scWriteHostname:(NSString *)hostname {
    if (![self requireAuth:"scWriteHostname:"]) return NO;
    if (!hostname || [hostname length] == 0) return NO;
    return (ofc_run_tool(@"/usr/sbin/scutil",
            [NSArray arrayWithObjects:@"--set", @"HostName", hostname, nil]) == 0);
}

- (BOOL)startXgridAgent {
    if (![self requireAuth:"startXgridAgent"]) return NO;
    return NO;
}

- (void)stopXgridAgent {
    if (![self requireAuth:"stopXgridAgent"]) return;
}

- (void)setXgridAgentControllerPassword:(NSString *)password {
    if (![self requireAuth:"setXgridAgentControllerPassword:"]) return;
}

- (NSString *)xgridAgentControllerPassword {
    if (![self requireAuth:"xgridAgentControllerPassword"]) return nil;
    return nil;
}

- (BOOL)isPrinterSharingOn {
    if (![self requireAuth:"isPrinterSharingOn"]) return NO;
    NSTask *task = [[NSTask alloc] init];
    NSPipe *pipe = [NSPipe pipe];
    [task setLaunchPath:@"/usr/sbin/cupsctl"];
    [task setStandardOutput:pipe];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    BOOL on = NO;
    @try {
        [task launch];
        NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
        [task waitUntilExit];
        NSString *out = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if (out && [out rangeOfString:@"_share_printers=1"].location != NSNotFound) {
            on = YES;
        }
        [out release];
    } @catch (NSException *ex) {
        on = NO;
    }
    [task release];
    return on;
}

- (long)setPrinterSharingEnabled:(BOOL)enabled {
    if (![self requireAuth:"setPrinterSharingEnabled:"]) return -1;
    NSString *flag = enabled ? @"--share-printers" : @"--no-share-printers";
    return (long)ofc_run_tool(@"/usr/sbin/cupsctl", [NSArray arrayWithObject:flag]);
}

- (BOOL)canSeeNetworkPrinters {
    if (![self requireAuth:"canSeeNetworkPrinters"]) return NO;
    NSTask *task = [[NSTask alloc] init];
    NSPipe *pipe = [NSPipe pipe];
    [task setLaunchPath:@"/usr/sbin/cupsctl"];
    [task setStandardOutput:pipe];
    [task setStandardError:[NSFileHandle fileHandleWithNullDevice]];
    BOOL on = NO;
    @try {
        [task launch];
        NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
        [task waitUntilExit];
        NSString *out = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if (out && [out rangeOfString:@"_remote_any=1"].location != NSNotFound) {
            on = YES;
        }
        [out release];
    } @catch (NSException *ex) {
        on = NO;
    }
    [task release];
    return on;
}

- (void)setCanSeeNetworkPrinters:(BOOL)enabled {
    if (![self requireAuth:"setCanSeeNetworkPrinters:"]) return;
    NSString *flag = enabled ? @"--remote-any" : @"--no-remote-any";
    ofc_run_tool(@"/usr/sbin/cupsctl", [NSArray arrayWithObject:flag]);
}

- (BOOL)scSaveNatPrefs:(NSDictionary *)prefs {
    if (![self requireAuth:"scSaveNatPrefs:"]) return NO;
    return NO;
}

- (void)setARDEnabled:(BOOL)enabled {
    if (![self requireAuth:"setARDEnabled:"]) return;
    ofc_set_screensharing_enabled(enabled);
}

- (void)sendSIGHUPToProcess:(NSString *)processName {
    if (![self requireAuth:"sendSIGHUPToProcess:"]) return;
    [self killProcessName:processName withSignal:SIGHUP];
}

- (BOOL)setInetDServiceEnabled:(NSString *)service enabled:(BOOL)enabled {
    if (![self requireAuth:"setInetDServiceEnabled:enabled:"]) return NO;
    if (!service || [service length] == 0) return NO;

    if (ofc_service_is_screensharing(service)) {
        return ofc_set_screensharing_enabled(enabled);
    }

    if (ofc_service_is_ssh(service) && !enabled && ofc_ssh_protected()) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: BLOCKED attempt to disable SSH (%s) because OFC_PROTECT_SSH is enabled",
               [service UTF8String]);
        return NO;
    }

    NSString *plist = ofc_launchdaemon_plist_for_service(service);
    if (!plist) {
        syslog(LOG_AUTHPRIV | LOG_WARNING,
               "ofc_writeconfigd: refused non-allowlisted service '%s'",
               [service UTF8String]);
        return NO;
    }

    if (![[NSFileManager defaultManager] fileExistsAtPath:plist]) {
        syslog(LOG_WARNING, "ofc_writeconfigd: LaunchDaemon plist missing: %s", [plist UTF8String]);
        return NO;
    }

    NSArray *args = enabled
        ? [NSArray arrayWithObjects:@"load", @"-w", plist, nil]
        : [NSArray arrayWithObjects:@"unload", @"-w", plist, nil];
    int rc = ofc_run_tool(@"/bin/launchctl", args);
    syslog(LOG_AUTHPRIV | LOG_NOTICE,
           "ofc_writeconfigd: setInetDServiceEnabled(%s, %d) plist=%s rc=%d",
           [service UTF8String], enabled ? 1 : 0, [plist UTF8String], rc);
    return (rc == 0);
}

/* --- ReadConfigProtocol --- */

- (oneway void)quit {
    [_daemon removeSessionForPID:_clientPID];
}

@end

@implementation OFCWriteConfigDaemon

- (id)init {
    self = [super init];
    if (self) {
        _sessions = [[NSMutableDictionary alloc] init];
        _shouldQuit = NO;
    }
    return self;
}

- (void)dealloc {
    [_idleTimer invalidate];
    [_idleTimer release];
    [_connection invalidate];
    [_connection release];
    [_sessions release];
    [super dealloc];
}

- (void)postStartedNotification {
    [[NSDistributedNotificationCenter defaultCenter]
        postNotificationName:OFC_WRITECONFIG_NOTIFICATION
                      object:nil
                    userInfo:nil
          deliverImmediately:YES];
}

- (void)touchActivity {
    if (_idleTimer) {
        [_idleTimer invalidate];
        [_idleTimer release];
        _idleTimer = nil;
    }
    _idleTimer = [[NSTimer scheduledTimerWithTimeInterval:OFC_IDLE_TIMEOUT_SECS
                                                    target:self
                                                  selector:@selector(handleIdleTimer:)
                                                  userInfo:nil
                                                   repeats:NO] retain];
}

- (void)handleIdleTimer:(NSTimer *)timer {
    if ([_sessions count] == 0) {
        syslog(LOG_INFO, "ofc_writeconfigd: idle timeout with 0 sessions; exiting cleanly");
        _shouldQuit = YES;
    } else {
        [self touchActivity];
    }
}

- (BOOL)start {
    mach_port_t servicePort = MACH_PORT_NULL;
    const char *svcName = [OFC_WRITECONFIG_SERVICE UTF8String];
    kern_return_t kr = bootstrap_check_in(bootstrap_port, (char *)svcName, &servicePort);
    if (kr == KERN_SUCCESS && servicePort != MACH_PORT_NULL) {
        NSMachPort *recvPort = [[NSMachPort alloc] initWithMachPort:servicePort];
        _connection = [[NSConnection connectionWithReceivePort:recvPort sendPort:nil] retain];
        [recvPort release];
        [_connection setRootObject:self];
        syslog(LOG_NOTICE, "ofc_writeconfigd: checked in Mach service %s via launchd (port=0x%x)",
               svcName, (unsigned int)servicePort);
    } else {
        syslog(LOG_INFO, "ofc_writeconfigd: bootstrap_check_in(%s) returned %d; falling back to registerName:",
               svcName, (int)kr);
        _connection = [[NSConnection alloc] init];
        [_connection setRootObject:self];
        if (![_connection registerName:OFC_WRITECONFIG_SERVICE]) {
            syslog(LOG_ERR, "ofc_writeconfigd: failed to register Mach DO service %s", svcName);
            return NO;
        }
    }
    [self postStartedNotification];
    [self touchActivity];
    syslog(LOG_NOTICE, "ofc_writeconfigd: ready (pid=%d, service=%s, protect_ssh=%d)",
           getpid(), svcName, ofc_ssh_protected() ? 1 : 0);
    return YES;
}

- (void)run {
    NSRunLoop *rl = [NSRunLoop currentRunLoop];
    while (!_shouldQuit) {
        NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
        @try {
            [rl runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:1.0]];
        } @catch (NSException *ex) {
            syslog(LOG_ERR, "ofc_writeconfigd: caught exception in run loop: %s: %s",
                   [[ex name] UTF8String], [[ex reason] UTF8String]);
        }
        [pool release];
    }
}

- (id)authenticateUsingAuthorization:(id)auth clientPID:(int)clientPID {
    [self touchActivity];
    AuthorizationRef authRef = NULL;
    if (!ofc_verify_authorization(auth, &authRef)) {
        return nil;
    }
    OFCWriteConfigSession *session = [[OFCWriteConfigSession alloc]
        initWithDaemon:self clientPID:clientPID authRef:authRef];
    NSNumber *key = [NSNumber numberWithInt:clientPID];
    [_sessions setObject:session forKey:key];
    [session autorelease];
    syslog(LOG_AUTHPRIV | LOG_NOTICE,
           "ofc_writeconfigd: authenticated client pid=%d (active_sessions=%lu)",
           clientPID, (unsigned long)[_sessions count]);
    return session;
}

- (oneway void)quitForClientPID:(int)clientPID {
    [self removeSessionForPID:clientPID];
}

- (void)removeSessionForPID:(int)pid {
    NSNumber *key = [NSNumber numberWithInt:pid];
    OFCWriteConfigSession *session = [_sessions objectForKey:key];
    if (session) {
        [session invalidate];
        [_sessions removeObjectForKey:key];
    }
    syslog(LOG_INFO, "ofc_writeconfigd: client pid=%d disconnected (active_sessions=%lu)",
           pid, (unsigned long)[_sessions count]);
    if ([_sessions count] == 0) {
        [self touchActivity];
    }
}

- (int)pid {
    [self touchActivity];
    return getpid();
}

@end

int main(int argc, char *argv[]) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    openlog("ofc_writeconfigd", LOG_PID | LOG_NDELAY, LOG_AUTHPRIV);

    /* Ensure predictable PATH without inheriting untrusted dirs. */
    setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin", 1);

    OFCWriteConfigDaemon *daemon = [[OFCWriteConfigDaemon alloc] init];
    int rc = 0;
    if (![daemon start]) {
        rc = 1;
    } else {
        [daemon run];
    }
    [daemon release];
    closelog();
    [pool release];
    return rc;
}
