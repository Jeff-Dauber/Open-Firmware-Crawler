/*
 * OFCBiosInstaller.m -- Native PPC32 Cocoa Persistent Installer for OFC-BIOS v2.2.0
 *
 * 1. Strict hardware allowlist via sysctlbyname("hw.model"): ONLY Power Mac G5
 *    desktops (PowerMac7,2 / 7,3 / 9,1 / 11,2) and iMac G5s (PowerMac8,1 / 8,2 / 12,1).
 * 2. Mandatory NSCriticalAlertStyle warning popup disclaiming all liability
 *    for hardware damage, thermal/LCS faults, data loss, or non-booting states.
 * 3. Safe default button ("Cancel"), plus "Install OFC-BIOS v2.2.0" and
 *    "Restore Stock Apple Boot", executing /usr/local/ofc/ofc_bios_nvram_helper.py
 *    via Security.framework AuthorizationExecuteWithPrivileges.
 */

#import <Cocoa/Cocoa.h>
#import <Security/Authorization.h>
#import <Security/AuthorizationTags.h>
#include <sys/sysctl.h>
#include <stdio.h>
#include <string.h>

static NSString *const kHelperPath = @"/usr/local/ofc/ofc_bios_nvram_helper.py";
static NSString *const kPythonPath = @"/usr/bin/python";

static NSString *getHardwareModel(void) {
    char buf[128];
    size_t sz = sizeof(buf);
    memset(buf, 0, sizeof(buf));
    if (sysctlbyname("hw.model", buf, &sz, NULL, 0) != 0) {
        return @"unknown";
    }
    return [NSString stringWithUTF8String:buf];
}

static BOOL isSupportedG5Model(NSString *model) {
    NSArray *allowed = [NSArray arrayWithObjects:
        @"PowerMac7,2",
        @"PowerMac7,3",
        @"PowerMac8,1",
        @"PowerMac8,2",
        @"PowerMac9,1",
        @"PowerMac11,2",
        @"PowerMac12,1",
        nil];
    return [allowed containsObject:[model stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]];
}

static NSString *readCommandOutput(NSString *launchPath, NSArray *args) {
    NSTask *task = [[NSTask alloc] init];
    NSPipe *pipe = [NSPipe pipe];
    [task setLaunchPath:launchPath];
    [task setArguments:args];
    [task setStandardOutput:pipe];
    [task setStandardError:pipe];
    NSString *result = @"";
    @try {
        [task launch];
        NSData *data = [[pipe fileHandleForReading] readDataToEndOfFile];
        [task waitUntilExit];
        if (data && [data length] > 0) {
            NSString *s = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
            if (s) {
                result = [[s stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]] retain];
                [s release];
            }
        }
    } @catch (NSException *ex) {
        result = [[NSString stringWithFormat:@"error: %@", [ex reason]] retain];
    }
    [task release];
    return [result autorelease];
}

static NSString *getNvramValue(NSString *key) {
    NSString *out = readCommandOutput(@"/usr/sbin/nvram", [NSArray arrayWithObject:key]);
    NSRange tab = [out rangeOfString:@"\t"];
    if (tab.location != NSNotFound) {
        return [[out substringFromIndex:tab.location + 1] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    }
    if ([out rangeOfString:@"not found"].location != NSNotFound || [out rangeOfString:@"Error"].location != NSNotFound) {
        return @"(not set)";
    }
    return [out length] ? out : @"(not set)";
}

static OSStatus runHelperPrivileged(BOOL doInstall, NSString **outMsg) {
    AuthorizationRef authRef = NULL;
    OSStatus status = AuthorizationCreate(NULL, kAuthorizationEmptyEnvironment, kAuthorizationFlagDefaults, &authRef);
    if (status != errAuthorizationSuccess) {
        *outMsg = [NSString stringWithFormat:@"AuthorizationCreate failed (%d).", (int)status];
        return status;
    }

    AuthorizationItem right = { kAuthorizationRightExecute, 0, NULL, 0 };
    AuthorizationRights rights = { 1, &right };
    AuthorizationFlags flags = kAuthorizationFlagDefaults |
                               kAuthorizationFlagInteractionAllowed |
                               kAuthorizationFlagPreAuthorize |
                               kAuthorizationFlagExtendRights;

    status = AuthorizationCopyRights(authRef, &rights, NULL, flags, NULL);
    if (status != errAuthorizationSuccess) {
        AuthorizationFree(authRef, kAuthorizationFlagDefaults);
        *outMsg = @"Administrator authorization was canceled or denied. No NVRAM changes were made.";
        return status;
    }

    char *tool = (char *)[kPythonPath fileSystemRepresentation];
    char *script = (char *)[kHelperPath fileSystemRepresentation];
    char *argsInstall[] = { script, "--install", "--accept-risk", NULL };
    char *argsRestore[] = { script, "--restore-stock", NULL };
    char **argv = doInstall ? argsInstall : argsRestore;

    FILE *commPipe = NULL;
    status = AuthorizationExecuteWithPrivileges(authRef, tool, kAuthorizationFlagDefaults, argv, &commPipe);
    NSMutableString *captured = [NSMutableString string];
    if (commPipe) {
        char buf[512];
        size_t n;
        while ((n = fread(buf, 1, sizeof(buf) - 1, commPipe)) > 0) {
            buf[n] = '\0';
            [captured appendFormat:@"%s", buf];
        }
        fclose(commPipe);
    }
    AuthorizationFree(authRef, kAuthorizationFlagDefaults);

    if (status != errAuthorizationSuccess) {
        *outMsg = [NSString stringWithFormat:@"Privileged execution failed (%d).\n%@", (int)status, captured];
        return status;
    }
    NSString *trimmed = [captured stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if ([trimmed hasPrefix:@"OK:"]) {
        *outMsg = trimmed;
        return errAuthorizationSuccess;
    }
    *outMsg = [trimmed length] ? trimmed : @"Helper returned unexpected output; verify nvram boot-command in Terminal.";
    return -1;
}

static void showAlert(NSAlertStyle style, NSString *title, NSString *body) {
    NSAlert *alert = [[NSAlert alloc] init];
    [alert setAlertStyle:style];
    [alert setMessageText:title];
    [alert setInformativeText:body];
    [alert addButtonWithTitle:@"OK"];
    [alert runModal];
    [alert release];
}

int main(int argc, const char *argv[]) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    [NSApplication sharedApplication];
    [NSApp activateIgnoringOtherApps:YES];

    NSString *model = getHardwareModel();
    if (!isSupportedG5Model(model)) {
        NSString *msg = [NSString stringWithFormat:
            @"Detected hardware model: %@\n\n"
             "OFC-BIOS v2.2.0 persistent installation supports ONLY Power Mac G5 Desktops "
             "(PowerMac7,2 / PowerMac7,3 / PowerMac9,1 / PowerMac11,2) and iMac G5s "
             "(PowerMac8,1 / PowerMac8,2 / PowerMac12,1).\n\n"
             "Installation aborted. Open Firmware NVRAM was NOT modified.",
            model];
        showAlert(NSCriticalAlertStyle, [NSString stringWithFormat:@"Unsupported Hardware (%@)", model], msg);
        [pool drain];
        return 2;
    }

    BOOL biosAtRoot = [[NSFileManager defaultManager] fileExistsAtPath:@"/ofc_boot.fth"] &&
                      [[NSFileManager defaultManager] fileExistsAtPath:@"/ofc_bios_v2.fth"];
    BOOL biosStaged = [[NSFileManager defaultManager] fileExistsAtPath:@"/Users/Shared/OFC Tools/BIOS/ofc_bios_v2.fth"];
    BOOL helperExists = [[NSFileManager defaultManager] fileExistsAtPath:kHelperPath];
    if (!helperExists) {
        showAlert(NSCriticalAlertStyle,
                  @"Missing OFC-BIOS Helper",
                  [NSString stringWithFormat:@"Required helper not found:\n%@\n\nRe-copy from OFC Tools or reinstall the OFC 10.8.5 package.", kHelperPath]);
        [pool drain];
        return 3;
    }

    NSString *bootCmd = getNvramValue(@"boot-command");
    NSString *biosStatus = biosAtRoot
        ? @"Found at /ofc_boot.fth & /ofc_bios_v2.fth"
        : (biosStaged ? @"Will stage from /Users/Shared/OFC Tools/BIOS/" : @"MISSING (copy BIOS .fth files first)");

    NSString *disclaimer = [NSString stringWithFormat:
        @"Detected Supported G5: %@\n"
         "Current NVRAM boot-command: %@\n"
         "BIOS Forth Files: %@\n\n"
         "WARNING -- USE AT YOUR OWN RISK -- ZERO WARRANTY.\n"
         "Installing OFC-BIOS v2.2.0 modifies Open Firmware NVRAM boot settings "
         "(setting boot-command=ofc-boot alongside your existing OS partitions). "
         "The OFC authors and contributors provide this software 'AS IS' and expressly "
         "disclaim ANY responsibility or liability for hardware damage, thermal or "
         "LCS pump faults, data loss, or unbootable states resulting from installing "
         "or using OFC software.\n\n"
         "On PowerMac11,2 (G5 Quad), the 42-byte 1.25 GHz SCOM cure in nvramrc is "
         "automatically preserved on BOTH install and restore.\n\n"
         "Recovery at any time: click 'Restore Stock Apple Boot' or hold Cmd+Opt+P+R at chime.",
        model, bootCmd, biosStatus];

    NSAlert *alert = [[NSAlert alloc] init];
    [alert setAlertStyle:NSCriticalAlertStyle];
    [alert setMessageText:@"OFC-BIOS v2.2.0 Persistent Installer -- Hardware Disclaimer"];
    [alert setInformativeText:disclaimer];
    [alert addButtonWithTitle:@"Cancel"];
    [alert addButtonWithTitle:@"I Understand & Accept Risk -- Install OFC-BIOS"];
    [alert addButtonWithTitle:@"Restore Stock Apple Boot"];

    NSInteger choice = [alert runModal];
    [alert release];

    if (choice == NSAlertFirstButtonReturn) {
        [pool drain];
        return 0;
    }

    BOOL doInstall = (choice == NSAlertSecondButtonReturn);
    NSString *outMsg = @"";
    OSStatus rc = runHelperPrivileged(doInstall, &outMsg);
    if (rc == errAuthorizationSuccess) {
        showAlert(NSInformationalAlertStyle,
                  doInstall ? @"OFC-BIOS v2.2.0 Installed" : @"Stock Apple Boot Restored",
                  outMsg);
        [pool drain];
        return 0;
    }
    showAlert(NSCriticalAlertStyle,
              @"OFC-BIOS Installer Stopped",
              outMsg);
    [pool drain];
    return 1;
}
