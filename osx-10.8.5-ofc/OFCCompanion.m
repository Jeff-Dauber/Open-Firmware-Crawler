#import <Cocoa/Cocoa.h>
#include <IOKit/IOKitLib.h>
#include <CoreFoundation/CoreFoundation.h>
#include <sys/sysctl.h>
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <math.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <unistd.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <dirent.h>

/* OFC-Companion v2.1.2 — Lightweight native PPC32 Cocoa Menu Bar Extra
   + Cyber-Telemetry Desktop Widget HUD (zero-fork, draggable, collapsible)
   + Dual-source data: OFC-Companion (IOKit sensors/fans, RAM disk, YT bridge)
     & OFC-Link (IODeviceTree:/options NVRAM, OFCV vault, MC :4249/:4242 state)
   + First-launch EULA / risk acceptance dialog (persisted in NSUserDefaults). */

#ifndef NSWindowCollectionBehaviorCanJoinAllSpaces
#define NSWindowCollectionBehaviorCanJoinAllSpaces (1 << 0)
#endif
#ifndef NSWindowCollectionBehaviorStationary
#define NSWindowCollectionBehaviorStationary (1 << 4)
#endif

static const int kLocalApiPort = 4250;
static const int kMcHttpPort   = 4249;
static const int kYtBridgePort = 4256; /* v2.1.2: probes native OFC-Net :4256/status (legacy :4255 retired) */
static const double kInboundFreshSec = 18.0;
static const int kMaxCores = 4;
static const int kTempHistLen = 60;

typedef struct {
    char label[12];
    int temp_valid;
    double temp_c;
    int vcore_valid;
    double vcore_v;
    int curr_valid;
    double current_a;
} OFCCoreInfo;

typedef struct {
    char model[64];
    char bios_version[64];
    char bios_path[256];
    int  bios_installed;
    int  cpu_count;
    uint64_t mem_mb;
    uint32_t cpu_mhz;
    int  guard_running;
    int  cpu_temp_valid;
    double cpu_temp_c;
    int  mc_connected;
    int  mc_rtt_ms;
    char mc_host[64];
    char mc_version[32];
    char mc_link_mode[24];
    char ofc_link_state[24];
    int  netboot_up;
    int  tls_proxy_up;
    uint64_t hb_seq;
    double last_mc_inbound_ts;
    double last_mc_outbound_ts;

    OFCCoreInfo cores[4];
    int  nb_valid;
    double nb_temp_c;
    int  gpu_valid;
    double gpu_temp_c;
    int  amb_valid;
    double amb_temp_c;
    int  pump_a_rpm;
    int  pump_b_rpm;
    int  air_fan_avg_rpm;
    int  air_fan_max_rpm;
    int  fan_count;

    int  clock_locked_125;
    int  clock_persistent_125;
    int  aftermarket_cpu_cool;
    int  ramdisk_total_mb;
    int  ramdisk_free_mb;
    int  yt_bridge_up;
    int  ytdlp_ok;
    char ytdlp_version[64];
    int  card_affinity_online_cpus;

    char nvram_boot_cmd[48];
    char nvram_boot_dev[96];
    int  nvramrc_armed;
    int  vault_ready;
    int  vault_mb;

    double temp_hist[60];
    int  temp_hist_count;
    int  temp_hist_head;
} OFCSnapshot;

static pthread_mutex_t g_state_lock = PTHREAD_MUTEX_INITIALIZER;
static char g_model[64] = "unknown";
static char g_bios_version[64] = "Not Installed";
static char g_bios_path[256] = "";
static int  g_bios_installed = 0;
static int  g_cpu_count = 0;
static uint64_t g_mem_mb = 0;
static uint32_t g_cpu_mhz = 0;
static int  g_guard_running = 0;
static int  g_cpu_temp_valid = 0;
static double g_cpu_temp_c = 0.0;
static int  g_mc_connected = 0;
static int  g_mc_rtt_ms = -1;
static char g_mc_host[64] = "";
static char g_mc_version[32] = "";
static char g_mc_link_mode[24] = "offline";
static char g_ofc_link_state[24] = "standby";
static int  g_netboot_up = 0;
static int  g_tls_proxy_up = 0;
static uint64_t g_hb_seq = 0;
static double g_last_mc_inbound_ts = 0.0;
static double g_last_mc_outbound_ts = 0.0;

static OFCCoreInfo g_cores[4];
static int    g_nb_valid = 0;
static double g_nb_temp_c = 0.0;
static int    g_gpu_valid = 0;
static double g_gpu_temp_c = 0.0;
static int    g_amb_valid = 0;
static double g_amb_temp_c = 0.0;
static int    g_pump_a_rpm = -1;
static int    g_pump_b_rpm = -1;
static int    g_air_fan_avg_rpm = 0;
static int    g_air_fan_max_rpm = 0;
static int    g_fan_count = 0;

static int    g_clock_locked_125 = 0;
static int    g_clock_persistent_125 = 0;
static int    g_aftermarket_cpu_cool = 0;
static int    g_ramdisk_total_mb = 0;
static int    g_ramdisk_free_mb = 0;
static int    g_yt_bridge_up = 0;
static int    g_ytdlp_ok = 0;
static char   g_ytdlp_version[64] = "";
static int    g_card_affinity_online_cpus = 0;

static char   g_nvram_boot_cmd[48] = "unknown";
static char   g_nvram_boot_dev[96] = "";
static int    g_nvramrc_armed = 0;
static int    g_vault_ready = 0;
static int    g_vault_mb = 0;

static double g_temp_hist[60];
static int    g_temp_hist_count = 0;
static int    g_temp_hist_head = 0;

static volatile int g_api_stop = 0;
static id g_delegate = nil;

static double now_sec(void) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (double)tv.tv_sec + (double)tv.tv_usec * 1e-6;
}

static void copy_str(char *dst, size_t cap, const char *src) {
    if (cap == 0) return;
    snprintf(dst, cap, "%s", src ? src : "");
}

static int is_allowed_lan_ip(uint32_t net_addr) {
    uint32_t ip = ntohl(net_addr);
    if ((ip & 0xFF000000U) == 0x7F000000U) return 1;
    if ((ip & 0xFF000000U) == 0x0A000000U) return 1;
    if ((ip & 0xFFFF0000U) == 0xC0A80000U) return 1;
    if ((ip & 0xFFF00000U) == 0xAC100000U) return 1;
    if ((ip & 0xFFFF0000U) == 0xA9FE0000U) return 1;
    return 0;
}

static void init_core_labels_locked(void) {
    const char *labels[4] = {"A0", "A1", "B0", "B1"};
    for (int i = 0; i < kMaxCores; i++) {
        copy_str(g_cores[i].label, sizeof(g_cores[i].label), labels[i]);
    }
}

static void read_sysctl_info(void) {
    char model[64] = {0};
    size_t sz = sizeof(model) - 1;
    if (sysctlbyname("hw.model", model, &sz, NULL, 0) != 0) copy_str(model, sizeof(model), "PowerPC");
    int ncpu = 0; sz = sizeof(ncpu);
    sysctlbyname("hw.ncpu", &ncpu, &sz, NULL, 0);
    uint64_t mem = 0; sz = sizeof(mem);
    sysctlbyname("hw.memsize", &mem, &sz, NULL, 0);
    uint64_t freq = 0; sz = sizeof(freq);
    sysctlbyname("hw.cpufrequency_max", &freq, &sz, NULL, 0);
    if (freq == 0) { sz = sizeof(freq); sysctlbyname("hw.cpufrequency", &freq, &sz, NULL, 0); }

    pthread_mutex_lock(&g_state_lock);
    copy_str(g_model, sizeof(g_model), model);
    g_cpu_count = ncpu > 0 ? ncpu : 1;
    g_mem_mb = mem / (1024ULL * 1024ULL);
    g_cpu_mhz = (uint32_t)(freq / 1000000ULL);
    init_core_labels_locked();
    pthread_mutex_unlock(&g_state_lock);
}

static int probe_bios_file(const char *path, char *out_path, size_t path_cap, char *out_ver, size_t ver_cap) {
    FILE *fp = fopen(path, "rb");
    if (!fp) return 0;
    copy_str(out_path, path_cap, path);
    copy_str(out_ver, ver_cap, "Installed (version unknown)");
    const size_t max_read = 262144;
    char *buf = (char *)malloc(max_read + 1);
    if (buf) {
        size_t n = fread(buf, 1, max_read, fp);
        buf[n] = '\0';
        const char *p = strstr(buf, "OFC-BIOS v");
        if (!p) p = strstr(buf, "OFC-Boot v");
        if (p) {
            char vbuf[48] = {0};
            size_t j = 0;
            while (p[j] && p[j] != '\n' && p[j] != '\r' && p[j] != '"' && j < sizeof(vbuf) - 1) {
                vbuf[j] = p[j];
                j++;
            }
            while (j > 0 && vbuf[j - 1] == ' ') vbuf[--j] = '\0';
            if (j > 0) copy_str(out_ver, ver_cap, vbuf);
        }
        free(buf);
    }
    fclose(fp);
    return 1;
}

static void detect_ofc_bios(void) {
    const char *fixed[] = {
        "/ofc_boot.fth",
        "/ofc_bios_v2.fth",
        "/usr/local/ofc/ofc_bios_v2.fth",
        NULL
    };
    const char *vol_files[] = {"ofc_boot.fth", "ofc_bios_v2.fth", NULL};
    int found = 0;
    char found_path[256] = {0};
    char found_ver[64] = "Not Installed";
    for (int i = 0; fixed[i] && !found; i++) {
        found = probe_bios_file(fixed[i], found_path, sizeof(found_path), found_ver, sizeof(found_ver));
    }
    if (!found) {
        DIR *dir = opendir("/Volumes");
        if (dir) {
            struct dirent *ent;
            while (!found && (ent = readdir(dir)) != NULL) {
                if (ent->d_name[0] == '.') continue;
                for (int i = 0; vol_files[i] && !found; i++) {
                    char cand[256];
                    snprintf(cand, sizeof(cand), "/Volumes/%s/%s", ent->d_name, vol_files[i]);
                    found = probe_bios_file(cand, found_path, sizeof(found_path), found_ver, sizeof(found_ver));
                }
            }
            closedir(dir);
        }
    }
    pthread_mutex_lock(&g_state_lock);
    g_bios_installed = found;
    copy_str(g_bios_path, sizeof(g_bios_path), found_path);
    copy_str(g_bios_version, sizeof(g_bios_version), found_ver);
    pthread_mutex_unlock(&g_state_lock);
}

static void cf_value_to_cstr(CFTypeRef ref, char *out, size_t cap) {
    if (!out || cap == 0) return;
    out[0] = '\0';
    if (!ref) return;
    CFTypeID tid = CFGetTypeID(ref);
    if (tid == CFStringGetTypeID()) {
        CFStringGetCString((CFStringRef)ref, out, (CFIndex)cap, kCFStringEncodingASCII);
    } else if (tid == CFDataGetTypeID()) {
        const UInt8 *bytes = CFDataGetBytePtr((CFDataRef)ref);
        CFIndex len = CFDataGetLength((CFDataRef)ref);
        size_t j = 0;
        for (CFIndex i = 0; i < len && j + 1 < cap; i++) {
            unsigned char c = bytes[i];
            if (c == 0) break;
            if (c >= 32 && c < 127) out[j++] = (char)c;
        }
        out[j] = '\0';
    } else if (tid == CFBooleanGetTypeID()) {
        copy_str(out, cap, CFBooleanGetValue((CFBooleanRef)ref) ? "true" : "false");
    }
}

static void read_ofc_link_local_iokit(void) {
    char boot_cmd[48] = "unknown";
    char boot_dev[96] = "";
    char use_nvram[16] = "";
    int nvram_armed = 0;

    char dt_path[512];
    memset(dt_path, 0, sizeof(dt_path));
    copy_str(dt_path, sizeof(dt_path), "IODeviceTree:/options");
    io_registry_entry_t opts = IORegistryEntryFromPath(kIOMasterPortDefault, dt_path);
    if (opts != 0) {
        CFTypeRef bc = IORegistryEntryCreateCFProperty(opts, CFSTR("boot-command"), kCFAllocatorDefault, 0);
        if (bc) {
            cf_value_to_cstr(bc, boot_cmd, sizeof(boot_cmd));
            CFRelease(bc);
        }
        CFTypeRef bd = IORegistryEntryCreateCFProperty(opts, CFSTR("boot-device"), kCFAllocatorDefault, 0);
        if (bd) {
            cf_value_to_cstr(bd, boot_dev, sizeof(boot_dev));
            CFRelease(bd);
        }
        CFTypeRef un = IORegistryEntryCreateCFProperty(opts, CFSTR("use-nvramrc?"), kCFAllocatorDefault, 0);
        if (un) {
            cf_value_to_cstr(un, use_nvram, sizeof(use_nvram));
            CFRelease(un);
        }
        IOObjectRelease(opts);
        if (boot_cmd[0] == '\0') copy_str(boot_cmd, sizeof(boot_cmd), "mac-boot");
        if (strcasecmp(use_nvram, "true") == 0) nvram_armed = 1;
    }

    int vault_ok = 0;
    int vault_mb = 0;
    struct stat vst;
    if (stat("/ofc_dumps.vault", &vst) == 0 && vst.st_size >= 4096) {
        FILE *vf = fopen("/ofc_dumps.vault", "rb");
        if (vf) {
            unsigned char magic[4] = {0};
            if (fread(magic, 1, 4, vf) == 4 && memcmp(magic, "OFCV", 4) == 0) {
                vault_ok = 1;
                vault_mb = (int)(vst.st_size / (1024LL * 1024LL));
            }
            fclose(vf);
        }
    }

    pthread_mutex_lock(&g_state_lock);
    copy_str(g_nvram_boot_cmd, sizeof(g_nvram_boot_cmd), boot_cmd);
    copy_str(g_nvram_boot_dev, sizeof(g_nvram_boot_dev), boot_dev);
    g_nvramrc_armed = nvram_armed;
    g_vault_ready = vault_ok;
    g_vault_mb = vault_mb;
    pthread_mutex_unlock(&g_state_lock);
}

static int probe_local_tcp(int port, int timeout_ms) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return 0;
#ifdef SO_NOSIGPIPE
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags >= 0) fcntl(fd, F_SETFL, flags | O_NONBLOCK);
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int rc = connect(fd, (struct sockaddr *)&addr, sizeof(addr));
    int ok = (rc == 0);
    if (!ok && errno == EINPROGRESS) {
        fd_set wfds;
        FD_ZERO(&wfds);
        FD_SET(fd, &wfds);
        struct timeval tv;
        tv.tv_sec = timeout_ms / 1000;
        tv.tv_usec = (timeout_ms % 1000) * 1000;
        if (select(fd + 1, NULL, &wfds, NULL, &tv) > 0) {
            int so_err = 0;
            socklen_t slen = sizeof(so_err);
            if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &so_err, &slen) == 0 && so_err == 0) {
                ok = 1;
            }
        }
    }
    close(fd);
    return ok;
}

static int is_process_running_substr(const char *needle) {
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
    size_t sz = 0;
    if (sysctl(mib, 4, NULL, &sz, NULL, 0) != 0 || sz == 0) return -1;
    struct kinfo_proc *procs = (struct kinfo_proc *)malloc(sz);
    if (!procs) return -1;
    if (sysctl(mib, 4, procs, &sz, NULL, 0) != 0) {
        free(procs);
        return -1;
    }
    int count = (int)(sz / sizeof(struct kinfo_proc));
    int found = 0;
    size_t arg_cap = 16384;
    char *argbuf = (char *)malloc(arg_cap);
    for (int i = 0; i < count && !found; i++) {
        pid_t pid = procs[i].kp_proc.p_pid;
        if (pid <= 1 || !argbuf) continue;
        int amib[3] = {CTL_KERN, KERN_PROCARGS2, pid};
        size_t asz = arg_cap;
        if (sysctl(amib, 3, argbuf, &asz, NULL, 0) == 0 && asz > sizeof(int)) {
            int argc = 0;
            memcpy(&argc, argbuf, sizeof(int));
            size_t pos = sizeof(int);
            while (pos < asz && argbuf[pos] != '\0') pos++;
            while (pos < asz && argbuf[pos] == '\0') pos++;
            for (int a = 0; a < argc && pos < asz; a++) {
                const char *arg = argbuf + pos;
                if (strstr(arg, needle) != NULL) {
                    found = 1;
                    break;
                }
                while (pos < asz && argbuf[pos] != '\0') pos++;
                pos++;
            }
        }
    }
    if (argbuf) free(argbuf);
    free(procs);
    return found;
}

static int has_root_python_proc(void) {
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0};
    size_t sz = 0;
    if (sysctl(mib, 4, NULL, &sz, NULL, 0) != 0 || sz == 0) return -1;
    struct kinfo_proc *procs = (struct kinfo_proc *)malloc(sz);
    if (!procs) return -1;
    if (sysctl(mib, 4, procs, &sz, NULL, 0) != 0) {
        free(procs);
        return -1;
    }
    int count = (int)(sz / sizeof(struct kinfo_proc));
    int found = 0;
    for (int i = 0; i < count; i++) {
        if ((procs[i].kp_eproc.e_ucred.cr_uid == 0 || procs[i].kp_eproc.e_pcred.p_ruid == 0) &&
            strncasecmp(procs[i].kp_proc.p_comm, "python", 6) == 0) {
            found = 1;
            break;
        }
    }
    free(procs);
    return found;
}

static void parse_json_str(const char *buf, const char *key, char *out, size_t cap);
static int  parse_json_bool(const char *buf, const char *key, int fallback);

static int probe_yt_bridge_health(int timeout_ms, int *ytdlp_ok_out, char *ver_out, size_t ver_cap) {
    if (ytdlp_ok_out) *ytdlp_ok_out = 0;
    if (ver_out && ver_cap > 0) ver_out[0] = '\0';
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return 0;
#ifdef SO_NOSIGPIPE
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags >= 0) fcntl(fd, F_SETFL, flags | O_NONBLOCK);
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)kYtBridgePort);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int rc = connect(fd, (struct sockaddr *)&addr, sizeof(addr));
    int connected = (rc == 0);
    if (!connected && errno == EINPROGRESS) {
        fd_set wfds;
        FD_ZERO(&wfds);
        FD_SET(fd, &wfds);
        struct timeval tv;
        tv.tv_sec = timeout_ms / 1000;
        tv.tv_usec = (timeout_ms % 1000) * 1000;
        if (select(fd + 1, NULL, &wfds, NULL, &tv) > 0) {
            int so_err = 0;
            socklen_t slen = sizeof(so_err);
            if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &so_err, &slen) == 0 && so_err == 0) {
                connected = 1;
            }
        }
    }
    if (!connected) {
        close(fd);
        return 0;
    }
    const char *req = "GET /status HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n";
    (void)send(fd, req, strlen(req), 0);
    char buf[2048];
    size_t total = 0;
    while (total + 1 < sizeof(buf)) {
        fd_set rfds;
        FD_ZERO(&rfds);
        FD_SET(fd, &rfds);
        struct timeval rtv;
        rtv.tv_sec = timeout_ms / 1000;
        rtv.tv_usec = (timeout_ms % 1000) * 1000;
        if (select(fd + 1, &rfds, NULL, NULL, &rtv) <= 0) break;
        ssize_t n = recv(fd, buf + total, sizeof(buf) - 1 - total, 0);
        if (n <= 0) break;
        total += (size_t)n;
    }
    buf[total] = '\0';
    close(fd);
    const char *body = strstr(buf, "\r\n\r\n");
    body = body ? (body + 4) : buf;
    if (body[0] != '\0' && (strstr(body, "\"ok\":true") || strstr(body, "\"ok\": true"))) {
        if (ytdlp_ok_out) *ytdlp_ok_out = parse_json_bool(body, "multiProcess", 0);
        if (ver_out && ver_cap > 0) copy_str(ver_out, ver_cap, "native-mse");
        return 1;
    }
    return 0;
}

static int read_online_cpus_sysctl(void) {
    int active = 0;
    size_t sz = sizeof(active);
    if (sysctlbyname("hw.activecpu", &active, &sz, NULL, 0) == 0 && active > 0) {
        return active;
    }
    int ncpu = 0;
    sz = sizeof(ncpu);
    if (sysctlbyname("hw.ncpu", &ncpu, &sz, NULL, 0) == 0 && ncpu > 0) {
        return ncpu;
    }
    return 0;
}

static int match_core_index(const char *loc) {
    if (!loc) return -1;
    /* Exclude ambient/inlet/pump/fan/slot sensors so AD7417 AMB never clobbers CPU A0 diode. */
    if (strstr(loc, "AMB") || strstr(loc, "amb") ||
        strstr(loc, "INLET") || strstr(loc, "inlet") ||
        strstr(loc, "AMBIENT") || strstr(loc, "ambient") ||
        strstr(loc, "PUMP") || strstr(loc, "pump") ||
        strstr(loc, "FAN") || strstr(loc, "fan") ||
        strstr(loc, "SLOT") || strstr(loc, "slot") ||
        strstr(loc, "SUPPLY") || strstr(loc, "supply")) {
        return -1;
    }
    if (strstr(loc, "CPU A0") || strstr(loc, "cpu a0")) return 0;
    if (strstr(loc, "CPU A1") || strstr(loc, "cpu a1")) return 1;
    if (strstr(loc, "CPU B0") || strstr(loc, "cpu b0")) return 2;
    if (strstr(loc, "CPU B1") || strstr(loc, "cpu b1")) return 3;
    if (strstr(loc, "CPU A") || strstr(loc, "cpu a")) return 0;
    if (strstr(loc, "CPU B") || strstr(loc, "cpu b")) return 2;
    return -1;
}

static void read_silicon_and_cooling_iokit(void) {
    OFCCoreInfo cores[4];
    memset(cores, 0, sizeof(cores));
    const char *labels[4] = {"A0", "A1", "B0", "B1"};
    for (int i = 0; i < 4; i++) copy_str(cores[i].label, sizeof(cores[i].label), labels[i]);

    int max_temp_ok = 0;
    double max_temp_c = 0.0;
    int nb_ok = 0; double nb_c = 0.0;
    int gpu_ok = 0; double gpu_c = 0.0;
    int amb_ok = 0; double amb_c = 0.0;

    /* 1. IOHWSensor pass (zero-fork 16.16 fixed-point) */
    io_iterator_t iter = 0;
    CFMutableDictionaryRef matching = IOServiceMatching("IOHWSensor");
    if (matching && IOServiceGetMatchingServices(kIOMasterPortDefault, matching, &iter) == KERN_SUCCESS && iter != 0) {
        io_object_t svc = 0;
        while ((svc = IOIteratorNext(iter)) != 0) {
            CFMutableDictionaryRef props = NULL;
            if (IORegistryEntryCreateCFProperties(svc, &props, kCFAllocatorDefault, 0) == KERN_SUCCESS && props) {
                char typeBuf[64] = {0};
                char locBuf[128] = {0};
                cf_value_to_cstr(CFDictionaryGetValue(props, CFSTR("type")), typeBuf, sizeof(typeBuf));
                cf_value_to_cstr(CFDictionaryGetValue(props, CFSTR("location")), locBuf, sizeof(locBuf));
                CFTypeRef valRef = CFDictionaryGetValue(props, CFSTR("current-value"));
                int64_t raw = 0;
                int has_num = (valRef && CFGetTypeID(valRef) == CFNumberGetTypeID() &&
                               CFNumberGetValue((CFNumberRef)valRef, kCFNumberSInt64Type, &raw));
                if (has_num) {
                    double val = (double)raw / 65536.0;
                    int ci = match_core_index(locBuf);
                    if (strstr(typeBuf, "temp") != NULL) {
                        if (ci >= 0 && ci < 4 && val > 0.0 && val < 130.0) {
                            cores[ci].temp_valid = 1;
                            cores[ci].temp_c = val;
                            if (!max_temp_ok || val > max_temp_c) {
                                max_temp_ok = 1;
                                max_temp_c = val;
                            }
                        } else if ((strstr(locBuf, "KODIAK") || strstr(locBuf, "U4") || strstr(locBuf, "NORTHBRIDGE")) && val > 0.0 && val < 130.0) {
                            nb_ok = 1; nb_c = val;
                        } else if ((strstr(locBuf, "gpu-diode") || strstr(locBuf, "GPU")) && val > 0.0 && val < 130.0) {
                            gpu_ok = 1; gpu_c = val;
                        } else if ((strstr(locBuf, "MLB INLET") || strstr(locBuf, "AMBIENT") || strstr(locBuf, "AMB")) && val > 0.0 && val < 100.0) {
                            amb_ok = 1; amb_c = val;
                        }
                    } else if (strstr(typeBuf, "voltage") != NULL && ci >= 0 && ci < 4) {
                        if (val > 0.4 && val < 2.2) {
                            cores[ci].vcore_valid = 1;
                            cores[ci].vcore_v = val;
                        }
                    } else if (strstr(typeBuf, "current") != NULL && ci >= 0 && ci < 4) {
                        if (val >= 0.0 && val < 120.0) {
                            cores[ci].curr_valid = 1;
                            cores[ci].current_a = val;
                        }
                    }
                }
                CFRelease(props);
            }
            IOObjectRelease(svc);
        }
        IOObjectRelease(iter);
    }

    /* 2. IOHWControl fan/pump pass (zero-fork) */
    int pump_a = -1, pump_b = -1;
    long air_sum = 0;
    int air_cnt = 0, air_max = 0;
    io_iterator_t citer = 0;
    CFMutableDictionaryRef cmatch = IOServiceMatching("IOHWControl");
    if (cmatch && IOServiceGetMatchingServices(kIOMasterPortDefault, cmatch, &citer) == KERN_SUCCESS && citer != 0) {
        io_object_t svc = 0;
        while ((svc = IOIteratorNext(citer)) != 0) {
            CFMutableDictionaryRef props = NULL;
            if (IORegistryEntryCreateCFProperties(svc, &props, kCFAllocatorDefault, 0) == KERN_SUCCESS && props) {
                char typeBuf[64] = {0};
                char locBuf[128] = {0};
                cf_value_to_cstr(CFDictionaryGetValue(props, CFSTR("type")), typeBuf, sizeof(typeBuf));
                cf_value_to_cstr(CFDictionaryGetValue(props, CFSTR("location")), locBuf, sizeof(locBuf));
                CFTypeRef valRef = CFDictionaryGetValue(props, CFSTR("current-value"));
                int64_t rpm = 0;
                if (strstr(typeBuf, "fan") != NULL && valRef && CFGetTypeID(valRef) == CFNumberGetTypeID() &&
                    CFNumberGetValue((CFNumberRef)valRef, kCFNumberSInt64Type, &rpm)) {
                    if (strstr(locBuf, "CPU A PUMP") || strstr(locBuf, "PUMP A")) {
                        pump_a = (int)rpm;
                    } else if (strstr(locBuf, "CPU B PUMP") || strstr(locBuf, "PUMP B")) {
                        pump_b = (int)rpm;
                    } else if (strstr(locBuf, "PUMP") == NULL && rpm >= 0 && rpm < 12000) {
                        air_sum += (long)rpm;
                        air_cnt++;
                        if ((int)rpm > air_max) air_max = (int)rpm;
                    }
                }
                CFRelease(props);
            }
            IOObjectRelease(svc);
        }
        IOObjectRelease(citer);
    }

    int running = is_process_running_substr("ofc_thermal_guard");
    if (running <= 0) {
        FILE *pf = fopen("/var/run/ofc_thermal_guard.pid", "r");
        if (!pf) pf = fopen("/tmp/ofc_thermal_guard.pid", "r");
        if (pf) {
            long pidv = 0;
            if (fscanf(pf, "%ld", &pidv) == 1 && pidv > 1 && (kill((pid_t)pidv, 0) == 0 || errno == EPERM)) {
                running = 1;
            }
            fclose(pf);
        }
    }
    if (running <= 0) {
        struct stat lst;
        if (access("/Library/LaunchDaemons/com.ofc.thermalguard.plist", F_OK) == 0 &&
            stat("/var/log/ofc_thermal_guard.log", &lst) == 0 && lst.st_size > 0 &&
            has_root_python_proc() > 0) {
            running = 1;
        }
    }
    /* Zero-fork only: is_process_running_substr() + has_root_python_proc() use sysctl KERN_PROC_ALL. */

    int lock_tmp = (access("/tmp/ofc_lock_125ghz", F_OK) == 0);
    int lock_etc = (access("/etc/ofc_lock_125ghz", F_OK) == 0);
    int aftermarket = (access("/etc/ofc_aftermarket_cooling.conf", F_OK) == 0);

    int rd_tot = 0, rd_free = 0;
    struct statfs sfs;
    if (statfs("/private/var/run/ofc_ram", &sfs) == 0 && strcmp(sfs.f_mntonname, "/private/var/run/ofc_ram") == 0) {
        rd_tot = (int)(((uint64_t)sfs.f_blocks * (uint64_t)sfs.f_bsize) / (1024ULL * 1024ULL));
        rd_free = (int)(((uint64_t)sfs.f_bavail * (uint64_t)sfs.f_bsize) / (1024ULL * 1024ULL));
    }

    int ytdlp_ok = 0;
    char ytdlp_ver[64] = "";
    int yt_up = probe_yt_bridge_health(200, &ytdlp_ok, ytdlp_ver, sizeof(ytdlp_ver));
    int online_cpus = read_online_cpus_sysctl();

    pthread_mutex_lock(&g_state_lock);
    g_guard_running = running > 0 ? 1 : 0;
    g_cpu_temp_valid = max_temp_ok;
    g_cpu_temp_c = max_temp_c;
    memcpy(g_cores, cores, sizeof(cores));
    g_nb_valid = nb_ok; g_nb_temp_c = nb_c;
    g_gpu_valid = gpu_ok; g_gpu_temp_c = gpu_c;
    g_amb_valid = amb_ok; g_amb_temp_c = amb_c;
    g_pump_a_rpm = pump_a;
    g_pump_b_rpm = pump_b;
    g_air_fan_avg_rpm = air_cnt > 0 ? (int)(air_sum / air_cnt) : 0;
    g_air_fan_max_rpm = air_max;
    g_fan_count = air_cnt;
    g_clock_locked_125 = (lock_tmp || lock_etc) ? 1 : 0;
    g_clock_persistent_125 = lock_etc ? 1 : 0;
    g_aftermarket_cpu_cool = aftermarket ? 1 : 0;
    g_ramdisk_total_mb = rd_tot;
    g_ramdisk_free_mb = rd_free;
    g_yt_bridge_up = yt_up;
    g_ytdlp_ok = ytdlp_ok;
    copy_str(g_ytdlp_version, sizeof(g_ytdlp_version), ytdlp_ver);
    g_card_affinity_online_cpus = online_cpus;
    if (max_temp_ok) {
        g_temp_hist[g_temp_hist_head] = max_temp_c;
        g_temp_hist_head = (g_temp_hist_head + 1) % kTempHistLen;
        if (g_temp_hist_count < kTempHistLen) g_temp_hist_count++;
    }
    pthread_mutex_unlock(&g_state_lock);
}

static void capture_snapshot(OFCSnapshot *s) {
    pthread_mutex_lock(&g_state_lock);
    copy_str(s->model, sizeof(s->model), g_model);
    copy_str(s->bios_version, sizeof(s->bios_version), g_bios_version);
    copy_str(s->bios_path, sizeof(s->bios_path), g_bios_path);
    s->bios_installed = g_bios_installed;
    s->cpu_count = g_cpu_count;
    s->mem_mb = g_mem_mb;
    s->cpu_mhz = g_cpu_mhz;
    s->guard_running = g_guard_running;
    s->cpu_temp_valid = g_cpu_temp_valid;
    s->cpu_temp_c = g_cpu_temp_c;
    s->mc_connected = g_mc_connected;
    s->mc_rtt_ms = g_mc_rtt_ms;
    copy_str(s->mc_host, sizeof(s->mc_host), g_mc_host);
    copy_str(s->mc_version, sizeof(s->mc_version), g_mc_version);
    copy_str(s->mc_link_mode, sizeof(s->mc_link_mode), g_mc_link_mode);
    copy_str(s->ofc_link_state, sizeof(s->ofc_link_state), g_ofc_link_state);
    s->netboot_up = g_netboot_up;
    s->tls_proxy_up = g_tls_proxy_up;
    s->hb_seq = g_hb_seq;
    s->last_mc_inbound_ts = g_last_mc_inbound_ts;
    s->last_mc_outbound_ts = g_last_mc_outbound_ts;
    memcpy(s->cores, g_cores, sizeof(g_cores));
    s->nb_valid = g_nb_valid; s->nb_temp_c = g_nb_temp_c;
    s->gpu_valid = g_gpu_valid; s->gpu_temp_c = g_gpu_temp_c;
    s->amb_valid = g_amb_valid; s->amb_temp_c = g_amb_temp_c;
    s->pump_a_rpm = g_pump_a_rpm;
    s->pump_b_rpm = g_pump_b_rpm;
    s->air_fan_avg_rpm = g_air_fan_avg_rpm;
    s->air_fan_max_rpm = g_air_fan_max_rpm;
    s->fan_count = g_fan_count;
    s->clock_locked_125 = g_clock_locked_125;
    s->clock_persistent_125 = g_clock_persistent_125;
    s->aftermarket_cpu_cool = g_aftermarket_cpu_cool;
    s->ramdisk_total_mb = g_ramdisk_total_mb;
    s->ramdisk_free_mb = g_ramdisk_free_mb;
    s->yt_bridge_up = g_yt_bridge_up;
    s->ytdlp_ok = g_ytdlp_ok;
    copy_str(s->ytdlp_version, sizeof(s->ytdlp_version), g_ytdlp_version);
    s->card_affinity_online_cpus = g_card_affinity_online_cpus;
    copy_str(s->nvram_boot_cmd, sizeof(s->nvram_boot_cmd), g_nvram_boot_cmd);
    copy_str(s->nvram_boot_dev, sizeof(s->nvram_boot_dev), g_nvram_boot_dev);
    s->nvramrc_armed = g_nvramrc_armed;
    s->vault_ready = g_vault_ready;
    s->vault_mb = g_vault_mb;
    memcpy(s->temp_hist, g_temp_hist, sizeof(g_temp_hist));
    s->temp_hist_count = g_temp_hist_count;
    s->temp_hist_head = g_temp_hist_head;
    pthread_mutex_unlock(&g_state_lock);
}

static void json_escape(const char *in, char *out, size_t cap) {
    size_t j = 0;
    for (size_t i = 0; in && in[i] && j + 2 < cap; i++) {
        unsigned char c = (unsigned char)in[i];
        if (c == '"' || c == '\\') {
            if (j + 3 >= cap) break;
            out[j++] = '\\'; out[j++] = (char)c;
        } else if (c == '\n') {
            if (j + 3 >= cap) break;
            out[j++] = '\\'; out[j++] = 'n';
        } else if (c == '\r') {
            if (j + 3 >= cap) break;
            out[j++] = '\\'; out[j++] = 'r';
        } else if (c == '\t') {
            if (j + 3 >= cap) break;
            out[j++] = '\\'; out[j++] = 't';
        } else if (c < 0x20) {
            continue;
        } else {
            out[j++] = (char)c;
        }
    }
    out[j] = '\0';
}

static void parse_query_param(const char *req, const char *key, char *out, size_t cap) {
    if (!req || !key || !out || cap == 0) return;
    size_t klen = strlen(key);
    const char *sp = strchr(req, ' ');
    if (!sp) return;
    const char *q = strchr(sp + 1, '?');
    const char *end = strchr(sp + 1, ' ');
    if (!q || (end && q >= end)) return;
    const char *p = q + 1;
    while (p && (!end || p < end)) {
        if (strncmp(p, key, klen) == 0 && p[klen] == '=') {
            const char *v = p + klen + 1;
            size_t j = 0;
            while (v[j] && v[j] != '&' && v[j] != ' ' && v[j] != '\r' && v[j] != '\n' && j + 1 < cap) {
                char c = v[j];
                if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                    (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_') {
                    out[j++] = c;
                } else {
                    break;
                }
            }
            out[j] = '\0';
            return;
        }
        const char *amp = strchr(p, '&');
        if (!amp || (end && amp >= end)) break;
        p = amp + 1;
    }
}

static void parse_json_str(const char *buf, const char *key, char *out, size_t cap) {
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    const char *p = strstr(buf, pat);
    if (!p) return;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t' || *p == ':') p++;
    if (*p != '"') return;
    p++;
    size_t j = 0;
    while (*p && *p != '"' && j + 1 < cap) {
        char c = *p++;
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_') {
            out[j++] = c;
        }
    }
    out[j] = '\0';
}

static int parse_json_bool(const char *buf, const char *key, int fallback) {
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    const char *p = strstr(buf, pat);
    if (!p) return fallback;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t' || *p == ':') p++;
    if (strncmp(p, "true", 4) == 0) return 1;
    if (strncmp(p, "false", 5) == 0) return 0;
    return fallback;
}

static void format_status_json(char *out, size_t cap) {
    OFCSnapshot s;
    capture_snapshot(&s);
    char model_e[128], ver_e[128], path_e[512], host_e[128], mcver_e[64], mode_e[48];
    char link_e[48], bcmd_e[96], ytdlp_ver_e[128];
    double now = now_sec();
    json_escape(s.model, model_e, sizeof(model_e));
    json_escape(s.bios_version, ver_e, sizeof(ver_e));
    json_escape(s.bios_path, path_e, sizeof(path_e));
    json_escape(s.mc_host, host_e, sizeof(host_e));
    json_escape(s.mc_version, mcver_e, sizeof(mcver_e));
    json_escape(s.mc_link_mode, mode_e, sizeof(mode_e));
    json_escape(s.ofc_link_state, link_e, sizeof(link_e));
    json_escape(s.nvram_boot_cmd, bcmd_e, sizeof(bcmd_e));
    json_escape(s.ytdlp_version, ytdlp_ver_e, sizeof(ytdlp_ver_e));

    double last_seen = s.last_mc_inbound_ts > s.last_mc_outbound_ts ? s.last_mc_inbound_ts : s.last_mc_outbound_ts;
    int age_sec = last_seen > 0.0 ? (int)(now - last_seen) : -1;

    char temp_json[32];
    if (s.cpu_temp_valid) snprintf(temp_json, sizeof(temp_json), "%.1f", s.cpu_temp_c);
    else snprintf(temp_json, sizeof(temp_json), "null");

    char nb_json[24], gpu_json[24], amb_json[24];
    if (s.nb_valid) snprintf(nb_json, sizeof(nb_json), "%.1f", s.nb_temp_c); else snprintf(nb_json, sizeof(nb_json), "null");
    if (s.gpu_valid) snprintf(gpu_json, sizeof(gpu_json), "%.1f", s.gpu_temp_c); else snprintf(gpu_json, sizeof(gpu_json), "null");
    if (s.amb_valid) snprintf(amb_json, sizeof(amb_json), "%.1f", s.amb_temp_c); else snprintf(amb_json, sizeof(amb_json), "null");

    char cores_json[512];
    size_t coff = 0;
    coff += (size_t)snprintf(cores_json + coff, sizeof(cores_json) - coff, "{");
    int wrote_any = 0;
    for (int i = 0; i < 4; i++) {
        if (!s.cores[i].temp_valid && !s.cores[i].vcore_valid) continue;
        if (wrote_any) coff += (size_t)snprintf(cores_json + coff, sizeof(cores_json) - coff, ",");
        double pw = (s.cores[i].vcore_valid && s.cores[i].curr_valid) ? (s.cores[i].vcore_v * s.cores[i].current_a) : 0.0;
        coff += (size_t)snprintf(cores_json + coff, sizeof(cores_json) - coff,
                                 "\"%s\":{\"temp_c\":%.1f,\"vcore_v\":%.3f,\"current_a\":%.1f,\"power_w\":%.1f}",
                                 s.cores[i].label,
                                 s.cores[i].temp_valid ? s.cores[i].temp_c : 0.0,
                                 s.cores[i].vcore_valid ? s.cores[i].vcore_v : 0.0,
                                 s.cores[i].curr_valid ? s.cores[i].current_a : 0.0,
                                 pw);
        wrote_any = 1;
    }
    snprintf(cores_json + coff, sizeof(cores_json) - coff, "}");

    snprintf(out, cap,
             "{\"app\":\"OFC-Companion\",\"version\":\"2.1.2\","
             "\"model\":\"%s\",\"cpu_count\":%d,\"cpu_mhz\":%u,\"ram_mb\":%llu,"
             "\"ofc_bios_installed\":%s,\"ofc_bios_version\":\"%s\",\"ofc_bios_path\":\"%s\","
             "\"thermal_guard_running\":%s,\"cpu_temp_c\":%s,"
             "\"mc_host\":\"%s\",\"mc_port\":%d,\"mc_connected\":%s,\"mc_rtt_ms\":%d,"
             "\"mc_version\":\"%s\",\"mc_link_mode\":\"%s\",\"mc_last_seen_sec\":%d,"
             "\"ofc_link_state\":\"%s\",\"netboot_up\":%s,\"tls_proxy_up\":%s,"
             "\"nvram_boot_cmd\":\"%s\",\"nvramrc_armed\":%s,"
             "\"vault_ready\":%s,\"vault_mb\":%d,"
             "\"clock_locked_125\":%s,\"aftermarket_cpu_cool\":%s,"
             "\"ramdisk_total_mb\":%d,\"ramdisk_free_mb\":%d,\"yt_bridge_up\":%s,"
             "\"ytdlp_ok\":%s,\"ytdlp_version\":\"%s\",\"card_affinity_online_cpus\":%d,"
             "\"nb_temp_c\":%s,\"gpu_temp_c\":%s,\"amb_temp_c\":%s,"
             "\"pump_a_rpm\":%d,\"pump_b_rpm\":%d,\"air_fan_avg_rpm\":%d,\"fan_count\":%d,"
             "\"cores\":%s,\"hb_seq\":%llu}\n",
             model_e, s.cpu_count, (unsigned)s.cpu_mhz, (unsigned long long)s.mem_mb,
             s.bios_installed ? "true" : "false", ver_e, path_e,
             s.guard_running ? "true" : "false", temp_json,
             host_e, kMcHttpPort, s.mc_connected ? "true" : "false", s.mc_rtt_ms,
             mcver_e, mode_e, age_sec,
             link_e, s.netboot_up ? "true" : "false", s.tls_proxy_up ? "true" : "false",
             bcmd_e, s.nvramrc_armed ? "true" : "false",
             s.vault_ready ? "true" : "false", s.vault_mb,
             s.clock_locked_125 ? "true" : "false", s.aftermarket_cpu_cool ? "true" : "false",
             s.ramdisk_total_mb, s.ramdisk_free_mb, s.yt_bridge_up ? "true" : "false",
             s.ytdlp_ok ? "true" : "false", ytdlp_ver_e, s.card_affinity_online_cpus,
             nb_json, gpu_json, amb_json,
             s.pump_a_rpm, s.pump_b_rpm, s.air_fan_avg_rpm, s.fan_count,
             cores_json, (unsigned long long)s.hb_seq);
}

static void refresh_link_state_locked(int outbound_ok, int update_outbound_ts, int rtt_ms, const char *mc_ver, double now) {
    int inbound_fresh = (g_last_mc_inbound_ts > 0.0 && (now - g_last_mc_inbound_ts) <= kInboundFreshSec);
    if (outbound_ok && update_outbound_ts) {
        g_last_mc_outbound_ts = now;
        g_mc_rtt_ms = rtt_ms;
    }
    if (mc_ver && mc_ver[0] != '\0') {
        copy_str(g_mc_version, sizeof(g_mc_version), mc_ver);
    }
    if (outbound_ok && inbound_fresh) {
        g_mc_connected = 1;
        copy_str(g_mc_link_mode, sizeof(g_mc_link_mode), "2-way");
    } else if (outbound_ok) {
        g_mc_connected = 1;
        copy_str(g_mc_link_mode, sizeof(g_mc_link_mode), "http-4249");
    } else if (inbound_fresh) {
        g_mc_connected = 1;
        g_mc_rtt_ms = -1;
        copy_str(g_mc_link_mode, sizeof(g_mc_link_mode), "mc-push");
    } else {
        g_mc_connected = 0;
        g_mc_rtt_ms = -1;
        copy_str(g_mc_link_mode, sizeof(g_mc_link_mode), "offline");
    }
}

static void write_all(int fd, const char *buf, size_t len) {
    size_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);
        if (n <= 0) break;
        off += (size_t)n;
    }
}

static void probe_mc_link(void) {
    char host[64];
    char body[2560];
    pthread_mutex_lock(&g_state_lock);
    g_hb_seq++;
    copy_str(host, sizeof(host), g_mc_host);
    pthread_mutex_unlock(&g_state_lock);
    format_status_json(body, sizeof(body));

    int outbound_ok = 0;
    int rtt_ms = -1;
    char mc_ver[32] = {0};
    char link_state[24] = "osx_standby";
    int netboot_up = 0;
    int tls_up = 0;

    int fd = -1;
    if (host[0] != '\0') fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd >= 0) {
#ifdef SO_NOSIGPIPE
        int one = 1;
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags >= 0) fcntl(fd, F_SETFL, flags | O_NONBLOCK);
        struct sockaddr_in addr;
        memset(&addr, 0, sizeof(addr));
        addr.sin_family = AF_INET;
        addr.sin_port = htons((uint16_t)kMcHttpPort);
        if (inet_pton(AF_INET, host, &addr.sin_addr) == 1) {
            struct timeval t0, t1;
            gettimeofday(&t0, NULL);
            int rc = connect(fd, (struct sockaddr *)&addr, sizeof(addr));
            int tcp_ok = (rc == 0);
            if (!tcp_ok && errno == EINPROGRESS) {
                fd_set wfds;
                FD_ZERO(&wfds);
                FD_SET(fd, &wfds);
                struct timeval tv; tv.tv_sec = 0; tv.tv_usec = 450000;
                if (select(fd + 1, NULL, &wfds, NULL, &tv) > 0) {
                    int so_err = 0; socklen_t slen = sizeof(so_err);
                    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &so_err, &slen) == 0 && so_err == 0) tcp_ok = 1;
                }
            }
            if (tcp_ok) {
                if (flags >= 0) fcntl(fd, F_SETFL, flags);
                struct timeval rtv; rtv.tv_sec = 0; rtv.tv_usec = 600000;
                setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &rtv, sizeof(rtv));
                setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &rtv, sizeof(rtv));
                char req[3072];
                int rlen = snprintf(req, sizeof(req),
                                    "POST /companion/heartbeat HTTP/1.1\r\n"
                                    "Host: %s:%d\r\n"
                                    "Content-Type: application/json\r\n"
                                    "Content-Length: %lu\r\n"
                                    "Connection: close\r\n\r\n%s",
                                    host, kMcHttpPort, (unsigned long)strlen(body), body);
                if (rlen > 0) {
                    write_all(fd, req, (size_t)rlen);
                    char resp[1536];
                    memset(resp, 0, sizeof(resp));
                    size_t total = 0;
                    while (total < sizeof(resp) - 1) {
                        ssize_t got = read(fd, resp + total, sizeof(resp) - 1 - total);
                        if (got > 0) { total += (size_t)got; continue; }
                        if (got < 0 && errno == EINTR) continue;
                        break;
                    }
                    if (total > 0 && strstr(resp, "200 OK") && strstr(resp, "ofc_mission_control")) {
                        outbound_ok = 1;
                        parse_json_str(resp, "version", mc_ver, sizeof(mc_ver));
                        parse_json_str(resp, "ofc_link_state", link_state, sizeof(link_state));
                        netboot_up = parse_json_bool(resp, "netboot_up", 0);
                        tls_up = parse_json_bool(resp, "tls_proxy_up", 0);
                        gettimeofday(&t1, NULL);
                        rtt_ms = (int)((t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_usec - t0.tv_usec) / 1000);
                    }
                }
            }
        }
        close(fd);
    }

    pthread_mutex_lock(&g_state_lock);
    if (outbound_ok) {
        copy_str(g_ofc_link_state, sizeof(g_ofc_link_state), link_state);
        g_netboot_up = netboot_up;
        g_tls_proxy_up = tls_up;
    }
    refresh_link_state_locked(outbound_ok, 1, rtt_ms, mc_ver, now_sec());
    pthread_mutex_unlock(&g_state_lock);
}

static void *local_api_thread(void *arg) {
    (void)arg;
    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) return NULL;
    int one = 1;
    setsockopt(sfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)kLocalApiPort);
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(sfd, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(sfd, 8) != 0) {
        close(sfd);
        return NULL;
    }
    while (!g_api_stop) {
        struct timeval tv; tv.tv_sec = 1; tv.tv_usec = 0;
        fd_set rfds; FD_ZERO(&rfds); FD_SET(sfd, &rfds);
        if (select(sfd + 1, &rfds, NULL, NULL, &tv) <= 0) continue;
        struct sockaddr_in peer;
        socklen_t plen = sizeof(peer);
        int cfd = accept(sfd, (struct sockaddr *)&peer, &plen);
        if (cfd < 0) continue;
        if (!is_allowed_lan_ip(peer.sin_addr.s_addr)) { close(cfd); continue; }
#ifdef SO_NOSIGPIPE
        setsockopt(cfd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
        struct timeval rtv; rtv.tv_sec = 1; rtv.tv_usec = 0;
        setsockopt(cfd, SOL_SOCKET, SO_RCVTIMEO, &rtv, sizeof(rtv));
        char req[1024];
        memset(req, 0, sizeof(req));
        ssize_t rn = read(cfd, req, sizeof(req) - 1);
        if (rn < 0) rn = 0;
        req[rn] = '\0';

        int is_hb = (strncmp(req, "GET /heartbeat", 14) == 0 ||
                     strncmp(req, "POST /heartbeat", 15) == 0);
        int is_status = (is_hb ||
                         strncmp(req, "GET /status.json ", 17) == 0 ||
                         strncmp(req, "GET /status.json?", 17) == 0 ||
                         strncmp(req, "GET / ", 6) == 0 ||
                         strncmp(req, "GET /health ", 12) == 0 ||
                         strncmp(req, "GET /health?", 12) == 0 ||
                         strncmp(req, "GET /status ", 12) == 0 ||
                         strncmp(req, "GET /status?", 12) == 0);
        if (is_hb) {
            char mc_ver[32] = {0};
            char mc_host_q[64] = {0};
            parse_query_param(req, "mc_ver", mc_ver, sizeof(mc_ver));
            parse_query_param(req, "mc_host", mc_host_q, sizeof(mc_host_q));
            if (!mc_ver[0]) parse_json_str(req, "version", mc_ver, sizeof(mc_ver));
            int valid_host = 0;
            struct in_addr ina;
            if (mc_host_q[0] && inet_aton(mc_host_q, &ina) && is_allowed_lan_ip(ina.s_addr)) valid_host = 1;
            pthread_mutex_lock(&g_state_lock);
            g_last_mc_inbound_ts = now_sec();
            if (mc_ver[0]) copy_str(g_mc_version, sizeof(g_mc_version), mc_ver);
            if (valid_host) copy_str(g_mc_host, sizeof(g_mc_host), mc_host_q);
            int outbound_fresh = (g_last_mc_outbound_ts > 0.0 && (g_last_mc_inbound_ts - g_last_mc_outbound_ts) <= kInboundFreshSec);
            refresh_link_state_locked(outbound_fresh, 0, g_mc_rtt_ms, mc_ver, g_last_mc_inbound_ts);
            pthread_mutex_unlock(&g_state_lock);
            if (g_delegate) {
                [g_delegate performSelectorOnMainThread:@selector(applyUIState) withObject:nil waitUntilDone:NO];
            }
        }
        if (is_status) {
            char body[2560];
            format_status_json(body, sizeof(body));
            char hdr[256];
            snprintf(hdr, sizeof(hdr),
                     "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                     "Content-Length: %lu\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",
                     (unsigned long)strlen(body));
            write_all(cfd, hdr, strlen(hdr));
            write_all(cfd, body, strlen(body));
        } else {
            const char *nf = "HTTP/1.1 404 Not Found\r\nContent-Type: text/plain\r\n"
                             "Content-Length: 10\r\nConnection: close\r\n\r\nNot Found\n";
            write_all(cfd, nf, strlen(nf));
        }
        close(cfd);
    }
    close(sfd);
    return NULL;
}

static void *heartbeat_worker_thread(void *arg) {
    (void)arg;
    read_sysctl_info();
    detect_ofc_bios();
    read_ofc_link_local_iokit();
    while (!g_api_stop) {
        NSAutoreleasePool *p = [[NSAutoreleasePool alloc] init];
        read_silicon_and_cooling_iokit();
        read_ofc_link_local_iokit();
        probe_mc_link();
        if (g_delegate) {
            [g_delegate performSelectorOnMainThread:@selector(applyUIState) withObject:nil waitUntilDone:NO];
        }
        [p release];
        for (int i = 0; i < 40 && !g_api_stop; i++) usleep(100000);
    }
    return NULL;
}

static NSImage *make_status_dot(NSColor *color) {
    NSImage *img = [[[NSImage alloc] initWithSize:NSMakeSize(10, 10)] autorelease];
    [img lockFocus];
    [color setFill];
    NSBezierPath *path = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(1, 1, 8, 8)];
    [path fill];
    [[NSColor colorWithCalibratedWhite:0.0 alpha:0.25] setStroke];
    [path setLineWidth:0.75];
    [path stroke];
    [img unlockFocus];
    return img;
}

static NSColor *temp_color(double c) {
    if (c >= 80.0) return [NSColor colorWithCalibratedRed:1.00 green:0.36 blue:0.36 alpha:1.0];
    if (c >= 70.0) return [NSColor colorWithCalibratedRed:0.98 green:0.68 blue:0.18 alpha:1.0];
    if (c >= 55.0) return [NSColor colorWithCalibratedRed:0.20 green:0.86 blue:0.48 alpha:1.0];
    return [NSColor colorWithCalibratedRed:0.28 green:0.78 blue:0.98 alpha:1.0];
}

static void draw_text(NSString *str, CGFloat x, CGFloat y, NSFont *font, NSColor *color) {
    NSDictionary *attrs = [NSDictionary dictionaryWithObjectsAndKeys:
                           font, NSFontAttributeName,
                           color, NSForegroundColorAttributeName,
                           nil];
    [str drawAtPoint:NSMakePoint(x, y) withAttributes:attrs];
}

static CGFloat text_width(NSString *str, NSFont *font) {
    NSDictionary *attrs = [NSDictionary dictionaryWithObjectsAndKeys:font, NSFontAttributeName, nil];
    return [str sizeWithAttributes:attrs].width;
}

static void draw_pill(NSRect r, NSString *label, NSFont *font, NSColor *bg, NSColor *border, NSColor *fg) {
    NSBezierPath *bp = [NSBezierPath bezierPathWithRoundedRect:r xRadius:4.0f yRadius:4.0f];
    [bg setFill];
    [bp fill];
    if (border) {
        [border setStroke];
        [bp setLineWidth:0.8f];
        [bp stroke];
    }
    NSDictionary *attrs = [NSDictionary dictionaryWithObjectsAndKeys:
                           font, NSFontAttributeName,
                           fg, NSForegroundColorAttributeName,
                           nil];
    NSSize sz = [label sizeWithAttributes:attrs];
    CGFloat tx = r.origin.x + (r.size.width - sz.width) * 0.5f;
    CGFloat ty = r.origin.y + (r.size.height - sz.height) * 0.5f + 0.5f;
    [label drawAtPoint:NSMakePoint(tx, ty) withAttributes:attrs];
}

@interface NSWorkspace (OFC106Compat)
- (BOOL)setDesktopImageURL:(NSURL *)url forScreen:(NSScreen *)screen options:(NSDictionary *)options error:(NSError **)error;
@end

@interface OFCStatusView : NSView {
    NSStatusItem *ownerItem;
    NSString *title;
    NSColor *dotColor;
    BOOL highlighted;
}
- (id)initWithFrame:(NSRect)frame statusItem:(NSStatusItem *)item;
- (void)setTitle:(NSString *)t dotColor:(NSColor *)c;
@end

@implementation OFCStatusView
- (id)initWithFrame:(NSRect)frame statusItem:(NSStatusItem *)item {
    self = [super initWithFrame:frame];
    if (self) {
        ownerItem = item;
        title = [@"OFC --C | OFF" copy];
        dotColor = [[NSColor colorWithCalibratedRed:0.95 green:0.65 blue:0.12 alpha:1.0] retain];
        highlighted = NO;
    }
    return self;
}
- (void)dealloc { [title release]; [dotColor release]; [super dealloc]; }
- (void)setTitle:(NSString *)t dotColor:(NSColor *)c {
    if (t != title) { [title release]; title = [t copy]; }
    if (c != dotColor) { [dotColor release]; dotColor = [c retain]; }
    NSDictionary *attrs = [NSDictionary dictionaryWithObjectsAndKeys:
                           [NSFont menuBarFontOfSize:13.0f], NSFontAttributeName,
                           [NSColor blackColor], NSForegroundColorAttributeName,
                           nil];
    NSSize sz = [title sizeWithAttributes:attrs];
    CGFloat w = (CGFloat)ceil(sz.width) + 28.0f;
    if (w < 118.0f) w = 118.0f;
    [self setFrameSize:NSMakeSize(w, 22.0f)];
    [ownerItem setLength:w];
    [self setNeedsDisplay:YES];
}
- (void)drawRect:(NSRect)rect {
    (void)rect;
    [ownerItem drawStatusBarBackgroundInRect:[self bounds] withHighlight:highlighted];
    [dotColor setFill];
    NSBezierPath *dot = [NSBezierPath bezierPathWithOvalInRect:NSMakeRect(6.0f, 7.0f, 8.0f, 8.0f)];
    [dot fill];
    [[NSColor colorWithCalibratedWhite:0.0 alpha:0.25] setStroke];
    [dot setLineWidth:0.75f];
    [dot stroke];
    NSColor *fg = highlighted ? [NSColor selectedMenuItemTextColor] : [NSColor blackColor];
    NSDictionary *attrs = [NSDictionary dictionaryWithObjectsAndKeys:
                           [NSFont menuBarFontOfSize:13.0f], NSFontAttributeName,
                           fg, NSForegroundColorAttributeName,
                           nil];
    NSSize sz = [title sizeWithAttributes:attrs];
    CGFloat ty = (CGFloat)floor((22.0f - sz.height) * 0.5f) + 1.0f;
    [title drawAtPoint:NSMakePoint(18.0f, ty) withAttributes:attrs];
}
- (void)mouseDown:(NSEvent *)event {
    (void)event;
    highlighted = YES;
    [self setNeedsDisplay:YES];
    [ownerItem popUpStatusItemMenu:[ownerItem menu]];
    highlighted = NO;
    [self setNeedsDisplay:YES];
}
@end

/* --- Desktop Widget HUD --- */

static const CGFloat kWidgetW = 340.0f;
static const CGFloat kWidgetHExpanded = 346.0f;
static const CGFloat kWidgetHCompact  = 80.0f;

@interface OFCDesktopWidgetWindow : NSWindow
@end
@implementation OFCDesktopWidgetWindow
- (BOOL)canBecomeKeyWindow { return NO; }
- (BOOL)canBecomeMainWindow { return NO; }
@end

@interface OFCDesktopWidgetView : NSView {
    id delegate;
    OFCSnapshot snap;
    BOOL compact;
    BOOL dragging;
    NSPoint dragStartScreen;
    NSPoint dragStartWinOrigin;
    int hoveredAction; /* 0 none, 1 compact, 2 close, 3 cool, 4 ping, 5 host */
    NSTrackingRectTag trackTag;
}
- (id)initWithFrame:(NSRect)frame delegate:(id)del;
- (void)updateSnapshot:(const OFCSnapshot *)s compact:(BOOL)isCompact;
@end

@implementation OFCDesktopWidgetView

- (id)initWithFrame:(NSRect)frame delegate:(id)del {
    self = [super initWithFrame:frame];
    if (self) {
        delegate = del;
        memset(&snap, 0, sizeof(snap));
        compact = NO;
        dragging = NO;
        hoveredAction = 0;
        trackTag = 0;
    }
    return self;
}

- (BOOL)acceptsFirstMouse:(NSEvent *)event { (void)event; return YES; }

- (void)updateTrackingAreasCompat {
    if (trackTag != 0) [self removeTrackingRect:trackTag];
    trackTag = [self addTrackingRect:[self bounds] owner:self userData:NULL assumeInside:NO];
}

- (void)setFrameSize:(NSSize)newSize {
    [super setFrameSize:newSize];
    [self updateTrackingAreasCompat];
}

- (void)viewDidMoveToWindow {
    [super viewDidMoveToWindow];
    if ([self window]) [self updateTrackingAreasCompat];
}

- (void)updateSnapshot:(const OFCSnapshot *)s compact:(BOOL)isCompact {
    if (s) memcpy(&snap, s, sizeof(snap));
    compact = isCompact;
    [self setNeedsDisplay:YES];
}

- (NSRect)rectCompactBtn { return NSMakeRect(kWidgetW - 50.0f, [self bounds].size.height - 25.0f, 19.0f, 17.0f); }
- (NSRect)rectCloseBtn   { return NSMakeRect(kWidgetW - 27.0f, [self bounds].size.height - 25.0f, 19.0f, 17.0f); }
- (NSRect)rectCoolBtn    { return NSMakeRect(12.0f, 10.0f, 102.0f, 22.0f); }
- (NSRect)rectPingBtn    { return NSMakeRect(119.0f, 10.0f, 102.0f, 22.0f); }
- (NSRect)rectHostBtn    { return NSMakeRect(226.0f, 10.0f, 102.0f, 22.0f); }

- (int)hitAction:(NSPoint)pt {
    if (NSPointInRect(pt, [self rectCompactBtn])) return 1;
    if (NSPointInRect(pt, [self rectCloseBtn])) return 2;
    if (!compact) {
        if (NSPointInRect(pt, [self rectCoolBtn])) return 3;
        if (NSPointInRect(pt, [self rectPingBtn])) return 4;
        if (NSPointInRect(pt, [self rectHostBtn])) return 5;
    }
    return 0;
}

- (void)mouseEntered:(NSEvent *)event { (void)event; [[self window] setAcceptsMouseMovedEvents:YES]; }
- (void)mouseExited:(NSEvent *)event {
    (void)event;
    if (hoveredAction != 0) { hoveredAction = 0; [self setNeedsDisplay:YES]; }
}
- (void)mouseMoved:(NSEvent *)event {
    NSPoint pt = [self convertPoint:[event locationInWindow] fromView:nil];
    int h = [self hitAction:pt];
    if (h != hoveredAction) { hoveredAction = h; [self setNeedsDisplay:YES]; }
}

- (void)mouseDown:(NSEvent *)event {
    NSPoint pt = [self convertPoint:[event locationInWindow] fromView:nil];
    int act = [self hitAction:pt];
    if (act != 0) {
        dragging = NO;
        if (act == 1) [delegate performSelector:@selector(onToggleWidgetCompact:) withObject:nil];
        else if (act == 2) [delegate performSelector:@selector(onHideWidget:) withObject:nil];
        else if (act == 3) [delegate performSelector:@selector(onToggleCoolingSilent:) withObject:nil];
        else if (act == 4) [delegate performSelector:@selector(onRefresh:) withObject:nil];
        else if (act == 5) [delegate performSelector:@selector(onConfigureHostFromWidget:) withObject:nil];
        return;
    }
    dragging = YES;
    dragStartScreen = [NSEvent mouseLocation];
    dragStartWinOrigin = [[self window] frame].origin;
}

- (void)mouseDragged:(NSEvent *)event {
    (void)event;
    if (!dragging) return;
    NSPoint cur = [NSEvent mouseLocation];
    NSPoint no = NSMakePoint(dragStartWinOrigin.x + (cur.x - dragStartScreen.x),
                             dragStartWinOrigin.y + (cur.y - dragStartScreen.y));
    [[self window] setFrameOrigin:no];
}

- (void)mouseUp:(NSEvent *)event {
    (void)event;
    if (dragging) {
        dragging = NO;
        NSPoint org = [[self window] frame].origin;
        [[NSUserDefaults standardUserDefaults] setFloat:(float)org.x forKey:@"OFCWidgetX"];
        [[NSUserDefaults standardUserDefaults] setFloat:(float)org.y forKey:@"OFCWidgetY"];
        [[NSUserDefaults standardUserDefaults] synchronize];
    }
}

- (void)drawRect:(NSRect)dirtyRect {
    (void)dirtyRect;
    NSRect b = [self bounds];
    CGFloat W = b.size.width;
    CGFloat H = b.size.height;

    NSColor *cyan     = [NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:1.0];
    NSColor *emerald  = [NSColor colorWithCalibratedRed:0.18 green:0.86 blue:0.46 alpha:1.0];
    NSColor *amber    = [NSColor colorWithCalibratedRed:0.96 green:0.68 blue:0.14 alpha:1.0];
    NSColor *coral    = [NSColor colorWithCalibratedRed:1.00 green:0.38 blue:0.38 alpha:1.0];
    NSColor *slate    = [NSColor colorWithCalibratedRed:0.58 green:0.66 blue:0.76 alpha:1.0];
    NSColor *bright   = [NSColor colorWithCalibratedRed:0.92 green:0.96 blue:1.00 alpha:1.0];

    NSFont *fTitle  = [NSFont boldSystemFontOfSize:10.5f];
    NSFont *fSec    = [NSFont boldSystemFontOfSize:9.0f];
    NSFont *fMono   = [NSFont fontWithName:@"Menlo" size:9.5f];
    if (!fMono) fMono = [NSFont fontWithName:@"Monaco" size:9.5f];
    if (!fMono) fMono = [NSFont userFixedPitchFontOfSize:9.5f];
    NSFont *fPill   = [NSFont boldSystemFontOfSize:8.5f];
    NSFont *fBtn    = [NSFont boldSystemFontOfSize:9.5f];

    /* Outer obsidian glass shell */
    NSRect shell = NSInsetRect(b, 0.75f, 0.75f);
    NSBezierPath *bgPath = [NSBezierPath bezierPathWithRoundedRect:shell xRadius:12.0f yRadius:12.0f];
    NSGradient *bgGrad = [[[NSGradient alloc] initWithStartingColor:[NSColor colorWithCalibratedRed:0.03 green:0.05 blue:0.09 alpha:0.92]
                                                        endingColor:[NSColor colorWithCalibratedRed:0.06 green:0.09 blue:0.15 alpha:0.90]] autorelease];
    [bgGrad drawInBezierPath:bgPath angle:90.0f];
    [[NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:0.48] setStroke];
    [bgPath setLineWidth:1.25f];
    [bgPath stroke];

    /* Top specular accent line */
    [[NSColor colorWithCalibratedRed:0.40 green:0.86 blue:1.00 alpha:0.35] setStroke];
    [NSBezierPath strokeLineFromPoint:NSMakePoint(16.0f, H - 1.8f) toPoint:NSMakePoint(W - 16.0f, H - 1.8f)];

    /* Header bar */
    NSColor *ledCol = snap.mc_connected ? emerald : (snap.guard_running ? cyan : amber);
    [[ledCol colorWithAlphaComponent:0.28f] setFill];
    [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(10.0f, H - 23.0f, 14.0f, 14.0f)] fill];
    [ledCol setFill];
    [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(13.0f, H - 20.0f, 8.0f, 8.0f)] fill];

    draw_text(@"OFC COMPANION  //  LINK HUD", 28.0f, H - 22.0f, fTitle, bright);
    draw_text(@"v2.1", 252.0f, H - 21.0f, fPill, slate);

    /* Compact / Close mini buttons */
    draw_pill([self rectCompactBtn], compact ? @"+" : @"-", fBtn,
              [NSColor colorWithCalibratedRed:0.10 green:0.16 blue:0.25 alpha:(hoveredAction == 1 ? 0.95f : 0.70f)],
              [NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:(hoveredAction == 1 ? 0.85f : 0.30f)],
              bright);
    draw_pill([self rectCloseBtn], @"x", fBtn,
              [NSColor colorWithCalibratedRed:0.22 green:0.09 blue:0.12 alpha:(hoveredAction == 2 ? 0.95f : 0.65f)],
              [NSColor colorWithCalibratedRed:1.00 green:0.38 blue:0.38 alpha:(hoveredAction == 2 ? 0.85f : 0.30f)],
              bright);

    /* Header divider */
    [[NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:0.20] setStroke];
    [NSBezierPath strokeLineFromPoint:NSMakePoint(10.0f, H - 31.0f) toPoint:NSMakePoint(W - 10.0f, H - 31.0f)];

    /* Compact mode fast strip */
    if (compact) {
        NSString *tStr = snap.cpu_temp_valid ? [NSString stringWithFormat:@"%.0fC", snap.cpu_temp_c] : @"--C";
        NSString *mStr = snap.mc_connected
            ? [NSString stringWithFormat:@"2-WAY %dms", snap.mc_rtt_ms >= 0 ? snap.mc_rtt_ms : 0]
            : @"STANDALONE";
        draw_text([NSString stringWithFormat:@"CPU MAX: %@   |   %s", tStr, snap.bios_installed ? snap.bios_version : "No BIOS"],
                  13.0f, 26.0f, fMono, bright);
        draw_pill(NSMakeRect(W - 102.0f, 23.0f, 90.0f, 17.0f), mStr, fPill,
                  snap.mc_connected ? [emerald colorWithAlphaComponent:0.18f] : [amber colorWithAlphaComponent:0.18f],
                  snap.mc_connected ? [emerald colorWithAlphaComponent:0.65f] : [amber colorWithAlphaComponent:0.65f],
                  snap.mc_connected ? emerald : amber);
        draw_text([NSString stringWithFormat:@"NVRAM: %s  |  RAM: %dM  |  %s",
                   snap.nvram_boot_cmd, snap.ramdisk_total_mb, snap.clock_locked_125 ? "1.25G Lock" : "Adaptive"],
                  13.0f, 9.0f, fPill, slate);
        return;
    }

    /* Card 1: OFC-Link & Mission Control */
    NSRect c1 = NSMakeRect(10.0f, H - 118.0f, W - 20.0f, 80.0f);
    NSBezierPath *c1p = [NSBezierPath bezierPathWithRoundedRect:c1 xRadius:7.0f yRadius:7.0f];
    [[NSColor colorWithCalibratedRed:0.06 green:0.10 blue:0.16 alpha:0.86] setFill];
    [c1p fill];
    [[NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:0.24] setStroke];
    [c1p setLineWidth:0.8f];
    [c1p stroke];

    draw_text(@"OFC-LINK & MISSION CONTROL", c1.origin.x + 9.0f, c1.origin.y + 62.0f, fSec, cyan);
    NSString *linkBadge = snap.mc_connected
        ? (snap.mc_rtt_ms >= 0 ? [NSString stringWithFormat:@"%s | %d ms", snap.mc_link_mode, snap.mc_rtt_ms]
                               : [NSString stringWithFormat:@"%s", snap.mc_link_mode])
        : @"OFFLINE";
    draw_pill(NSMakeRect(c1.origin.x + c1.size.width - 96.0f, c1.origin.y + 59.0f, 88.0f, 16.0f),
              [linkBadge uppercaseString], fPill,
              snap.mc_connected ? [emerald colorWithAlphaComponent:0.16f] : [amber colorWithAlphaComponent:0.16f],
              snap.mc_connected ? [emerald colorWithAlphaComponent:0.65f] : [amber colorWithAlphaComponent:0.65f],
              snap.mc_connected ? emerald : amber);

    NSString *hostLine = [NSString stringWithFormat:@"Host: %s:%d   MC %s   Seq #%llu",
                          snap.mc_host[0] ? snap.mc_host : "unconfigured", kMcHttpPort,
                          snap.mc_version[0] ? snap.mc_version : "--",
                          (unsigned long long)snap.hb_seq];
    draw_text(hostLine, c1.origin.x + 9.0f, c1.origin.y + 42.0f, fMono, bright);

    NSString *fwLine = [NSString stringWithFormat:@"%s | %s (%s) | :4242 %s",
                        snap.bios_installed ? snap.bios_version : "OFC-BIOS N/A",
                        snap.nvram_boot_cmd,
                        snap.nvramrc_armed ? "ARM" : "STK",
                        strcmp(snap.ofc_link_state, "of_live") == 0 ? "LIVE" : "STBY"];
    draw_text(fwLine, c1.origin.x + 9.0f, c1.origin.y + 26.0f, fMono, slate);

    CGFloat px = c1.origin.x + 8.0f;
    CGFloat py = c1.origin.y + 6.0f;
    CGFloat pw = 73.0f;
    draw_pill(NSMakeRect(px, py, pw, 15.0f),
              snap.guard_running ? @"GUARD ON" : @"GUARD OFF", fPill,
              snap.guard_running ? [emerald colorWithAlphaComponent:0.14f] : [coral colorWithAlphaComponent:0.18f],
              snap.guard_running ? [emerald colorWithAlphaComponent:0.55f] : [coral colorWithAlphaComponent:0.65f],
              snap.guard_running ? emerald : coral);
    px += pw + 4.0f;
    draw_pill(NSMakeRect(px, py, pw, 15.0f),
              snap.yt_bridge_up ? @"NET :4256 UP" : @"NET :4256 STBY", fPill,
              snap.yt_bridge_up ? [cyan colorWithAlphaComponent:0.15f] : [NSColor colorWithCalibratedWhite:0.2 alpha:0.28],
              snap.yt_bridge_up ? [cyan colorWithAlphaComponent:0.55f] : [NSColor colorWithCalibratedWhite:0.5 alpha:0.28],
              snap.yt_bridge_up ? cyan : slate);
    px += pw + 4.0f;
    draw_pill(NSMakeRect(px, py, pw, 15.0f),
              snap.ramdisk_total_mb > 0 ? [NSString stringWithFormat:@"RAM %dM", snap.ramdisk_total_mb] : @"RAM --", fPill,
              snap.ramdisk_total_mb > 0 ? [cyan colorWithAlphaComponent:0.15f] : [NSColor colorWithCalibratedWhite:0.2 alpha:0.28],
              snap.ramdisk_total_mb > 0 ? [cyan colorWithAlphaComponent:0.55f] : [NSColor colorWithCalibratedWhite:0.5 alpha:0.28],
              snap.ramdisk_total_mb > 0 ? cyan : slate);
    px += pw + 4.0f;
    draw_pill(NSMakeRect(px, py, pw, 15.0f),
              snap.vault_ready ? [NSString stringWithFormat:@"VAULT %dM", snap.vault_mb] : @"VAULT --", fPill,
              snap.vault_ready ? [emerald colorWithAlphaComponent:0.14f] : [NSColor colorWithCalibratedWhite:0.2 alpha:0.28],
              snap.vault_ready ? [emerald colorWithAlphaComponent:0.55f] : [NSColor colorWithCalibratedWhite:0.5 alpha:0.28],
              snap.vault_ready ? emerald : slate);

    /* Card 2: Silicon, Cooling & 60-Sample Sparkline */
    NSRect c2 = NSMakeRect(10.0f, 38.0f, W - 20.0f, H - 163.0f);
    NSBezierPath *c2p = [NSBezierPath bezierPathWithRoundedRect:c2 xRadius:7.0f yRadius:7.0f];
    [[NSColor colorWithCalibratedRed:0.06 green:0.10 blue:0.16 alpha:0.86] setFill];
    [c2p fill];
    [[NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:0.24] setStroke];
    [c2p setLineWidth:0.8f];
    [c2p stroke];

    draw_text(@"SILICON, COOLING & THERMAL HISTORY", c2.origin.x + 9.0f, c2.origin.y + c2.size.height - 17.0f, fSec, cyan);
    NSString *hwTag = [NSString stringWithFormat:@"%s | %lluM", snap.model, (unsigned long long)snap.mem_mb];
    CGFloat hwW = text_width(hwTag, fPill);
    draw_text(hwTag, c2.origin.x + c2.size.width - hwW - 9.0f, c2.origin.y + c2.size.height - 16.0f, fPill, slate);

    /* Per-core bars */
    int visibleCores = 0;
    for (int i = 0; i < 4; i++) {
        if (snap.cores[i].temp_valid) visibleCores++;
    }
    if (visibleCores == 0) visibleCores = 1;
    CGFloat rowY = c2.origin.y + c2.size.height - 34.0f;
    double maxA = -1.0, maxB = -1.0;
    for (int i = 0; i < 4; i++) {
        if (!snap.cores[i].temp_valid && !(i == 0 && visibleCores == 1)) continue;
        if (i <= 1 && snap.cores[i].temp_valid && snap.cores[i].temp_c > maxA) maxA = snap.cores[i].temp_c;
        if (i >= 2 && snap.cores[i].temp_valid && snap.cores[i].temp_c > maxB) maxB = snap.cores[i].temp_c;
        double tc = snap.cores[i].temp_valid ? snap.cores[i].temp_c : 0.0;
        double pw_w = (snap.cores[i].vcore_valid && snap.cores[i].curr_valid)
            ? (snap.cores[i].vcore_v * snap.cores[i].current_a) : 0.0;
        NSColor *bc = temp_color(tc);

        draw_text([NSString stringWithUTF8String:snap.cores[i].label], c2.origin.x + 9.0f, rowY - 1.0f, fMono, bright);
        NSRect track = NSMakeRect(c2.origin.x + 34.0f, rowY + 2.0f, 180.0f, 8.0f);
        NSBezierPath *tp = [NSBezierPath bezierPathWithRoundedRect:track xRadius:3.0f yRadius:3.0f];
        [[NSColor colorWithCalibratedRed:0.02 green:0.04 blue:0.07 alpha:0.95] setFill];
        [tp fill];
        double frac = (tc - 20.0) / 75.0;
        if (frac < 0.04) frac = 0.04;
        if (frac > 1.0) frac = 1.0;
        if (snap.cores[i].temp_valid) {
            NSRect fillR = NSMakeRect(track.origin.x, track.origin.y, track.size.width * (CGFloat)frac, track.size.height);
            NSBezierPath *fp = [NSBezierPath bezierPathWithRoundedRect:fillR xRadius:3.0f yRadius:3.0f];
            [bc setFill];
            [fp fill];
        }
        NSString *valStr = snap.cores[i].temp_valid
            ? [NSString stringWithFormat:@"%4.1fC %4.1fW", tc, pw_w]
            : @"  --.-C  --.-W";
        draw_text(valStr, c2.origin.x + 225.0f, rowY - 1.0f, fMono, snap.cores[i].temp_valid ? bc : slate);
        rowY -= 15.0f;
    }

    /* Secondary sensors line */
    NSString *dtStr = (maxA >= 0.0 && maxB >= 0.0) ? [NSString stringWithFormat:@"%.1fC", fabs(maxA - maxB)] : @"--";
    NSString *secLine = [NSString stringWithFormat:@"U4:%@  GPU:%@  dA-B:%@  Amb:%@",
                         snap.nb_valid ? [NSString stringWithFormat:@"%.0fC", snap.nb_temp_c] : @"--",
                         snap.gpu_valid ? [NSString stringWithFormat:@"%.0fC", snap.gpu_temp_c] : @"--",
                         dtStr,
                         snap.amb_valid ? [NSString stringWithFormat:@"%.0fC", snap.amb_temp_c] : @"--"];
    draw_text(secLine, c2.origin.x + 9.0f, c2.origin.y + 72.0f, fMono, slate);

    /* 60-sample CPU max temp sparkline */
    NSRect spk = NSMakeRect(c2.origin.x + 9.0f, c2.origin.y + 24.0f, c2.size.width - 18.0f, 44.0f);
    NSBezierPath *spkp = [NSBezierPath bezierPathWithRoundedRect:spk xRadius:4.0f yRadius:4.0f];
    [[NSColor colorWithCalibratedRed:0.02 green:0.04 blue:0.07 alpha:0.92] setFill];
    [spkp fill];
    [[NSColor colorWithCalibratedRed:0.22 green:0.74 blue:0.97 alpha:0.18] setStroke];
    [spkp setLineWidth:0.75f];
    [spkp stroke];

    /* Subtle horizontal guide lines */
    [[NSColor colorWithCalibratedWhite:1.0 alpha:0.06] setStroke];
    [NSBezierPath strokeLineFromPoint:NSMakePoint(spk.origin.x + 2, spk.origin.y + 15) toPoint:NSMakePoint(spk.origin.x + spk.size.width - 2, spk.origin.y + 15)];
    [NSBezierPath strokeLineFromPoint:NSMakePoint(spk.origin.x + 2, spk.origin.y + 30) toPoint:NSMakePoint(spk.origin.x + spk.size.width - 2, spk.origin.y + 30)];

    if (snap.temp_hist_count >= 1) {
        double lo = 1e9, hi = -1e9;
        for (int i = 0; i < snap.temp_hist_count; i++) {
            int idx = (snap.temp_hist_head - snap.temp_hist_count + i + kTempHistLen) % kTempHistLen;
            double v = snap.temp_hist[idx];
            if (v < lo) lo = v;
            if (v > hi) hi = v;
        }
        double plotLo = lo - 4.0;
        double plotHi = hi + 4.0;
        if (plotHi - plotLo < 16.0) { double mid = 0.5 * (plotLo + plotHi); plotLo = mid - 8.0; plotHi = mid + 8.0; }

        NSBezierPath *linePath = [NSBezierPath bezierPath];
        NSBezierPath *fillPath = [NSBezierPath bezierPath];
        int n = snap.temp_hist_count;
        CGFloat x0 = spk.origin.x + 3.0f;
        CGFloat xSpan = spk.size.width - 6.0f;
        CGFloat y0 = spk.origin.y + 3.0f;
        CGFloat ySpan = spk.size.height - 6.0f;

        for (int i = 0; i < n; i++) {
            int idx = (snap.temp_hist_head - n + i + kTempHistLen) % kTempHistLen;
            double v = snap.temp_hist[idx];
            CGFloat fx = (n == 1) ? x0 + xSpan : x0 + (xSpan * (CGFloat)i / (CGFloat)(n - 1));
            CGFloat fy = y0 + ySpan * (CGFloat)((v - plotLo) / (plotHi - plotLo));
            if (i == 0) {
                [linePath moveToPoint:NSMakePoint(fx, fy)];
                [fillPath moveToPoint:NSMakePoint(fx, y0)];
                [fillPath lineToPoint:NSMakePoint(fx, fy)];
            } else {
                [linePath lineToPoint:NSMakePoint(fx, fy)];
                [fillPath lineToPoint:NSMakePoint(fx, fy)];
            }
            if (i == n - 1) {
                [fillPath lineToPoint:NSMakePoint(fx, y0)];
                [fillPath closePath];
            }
        }
        NSColor *spkCol = temp_color(snap.cpu_temp_valid ? snap.cpu_temp_c : 50.0);
        [[spkCol colorWithAlphaComponent:0.16f] setFill];
        [fillPath fill];
        [spkCol setStroke];
        [linePath setLineWidth:1.5f];
        [linePath stroke];

        NSString *rangeTxt = [NSString stringWithFormat:@"%.0f-%.0fC (%d/60)", lo, hi, n];
        CGFloat rw = text_width(rangeTxt, fPill);
        draw_text(rangeTxt, c2.origin.x + c2.size.width - rw - 9.0f, c2.origin.y + 73.0f, fPill, slate);
    } else {
        draw_text(@"Sampling CPU thermal history...", spk.origin.x + 8.0f, spk.origin.y + 16.0f, fPill, slate);
    }

    /* Cooling & Clock strip */
    const char *clkStr = snap.clock_locked_125 ? "1.25G Quiet" : (snap.aftermarket_cpu_cool ? "Aftermkt CPU" : "2.5G Adaptive");
    NSString *pumpStr = snap.pump_a_rpm >= 0 ? [NSString stringWithFormat:@"Pump:%d", snap.pump_a_rpm] : @"Air";
    NSString *coolLine = [NSString stringWithFormat:@"%s | %@ | Fans:%d (%d)",
                          clkStr, pumpStr, snap.air_fan_avg_rpm, snap.fan_count];
    draw_text(coolLine, c2.origin.x + 9.0f, c2.origin.y + 6.0f, fMono, bright);

    /* Footer quick actions */
    draw_pill([self rectCoolBtn],
              snap.clock_locked_125 ? @"Unlock 2.5G" : @"Lock 1.25G", fBtn,
              [NSColor colorWithCalibratedRed:0.11 green:0.17 blue:0.26 alpha:(hoveredAction == 3 ? 0.98f : 0.80f)],
              snap.clock_locked_125 ? [amber colorWithAlphaComponent:0.80f] : [cyan colorWithAlphaComponent:(hoveredAction == 3 ? 0.85f : 0.40f)],
              snap.clock_locked_125 ? amber : bright);
    draw_pill([self rectPingBtn], @"Ping Link", fBtn,
              [NSColor colorWithCalibratedRed:0.11 green:0.17 blue:0.26 alpha:(hoveredAction == 4 ? 0.98f : 0.80f)],
              [cyan colorWithAlphaComponent:(hoveredAction == 4 ? 0.85f : 0.40f)],
              bright);
    draw_pill([self rectHostBtn], @"Host IP...", fBtn,
              [NSColor colorWithCalibratedRed:0.11 green:0.17 blue:0.26 alpha:(hoveredAction == 5 ? 0.98f : 0.80f)],
              [cyan colorWithAlphaComponent:(hoveredAction == 5 ? 0.85f : 0.40f)],
              bright);
}
@end

@interface OFCCompanionDelegate : NSObject {
    NSStatusItem *statusItem;
    OFCStatusView *statusView;
    OFCDesktopWidgetWindow *widgetWindow;
    OFCDesktopWidgetView *widgetView;
    BOOL widgetVisible;
    BOOL widgetCompact;
    BOOL widgetPinnedTop;
    NSMenu *menu;
    NSMenuItem *biosItem;
    NSMenuItem *mcItem;
    NSMenuItem *hwItem;
    NSMenuItem *guardItem;
    NSMenuItem *widgetVisItem;
    NSMenuItem *widgetCompactItem;
    NSMenuItem *widgetPinItem;
    pthread_t apiThread;
    pthread_t hbThread;
}
- (void)applyUIState;
- (void)showInfoAlert:(NSString *)title body:(NSString *)body;
- (void)onConfigureHost:(id)sender;
@end

@implementation OFCCompanionDelegate

- (void)applyWidgetGeometryAndLevel {
    if (!widgetWindow || !widgetView) return;
    CGFloat targetH = widgetCompact ? kWidgetHCompact : kWidgetHExpanded;
    NSRect cur = [widgetWindow frame];
    CGFloat topY = cur.origin.y + cur.size.height;
    NSRect next = NSMakeRect(cur.origin.x, topY - targetH, kWidgetW, targetH);
    [widgetWindow setFrame:next display:YES];
    [widgetView setFrameSize:NSMakeSize(kWidgetW, targetH)];
    NSInteger lvl = widgetPinnedTop ? NSFloatingWindowLevel : (kCGDesktopIconWindowLevel + 1);
    [widgetWindow setLevel:lvl];
    if ([widgetWindow respondsToSelector:@selector(setCollectionBehavior:)]) {
        [widgetWindow setCollectionBehavior:(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary)];
    }
    if (widgetVisible) [widgetWindow orderFrontRegardless];
    else [widgetWindow orderOut:nil];
    if (widgetVisItem) [widgetVisItem setTitle:(widgetVisible ? @"Hide Desktop Widget" : @"Show Desktop Widget")];
    if (widgetCompactItem) [widgetCompactItem setState:(widgetCompact ? NSOnState : NSOffState)];
    if (widgetPinItem) [widgetPinItem setState:(widgetPinnedTop ? NSOnState : NSOffState)];
}

- (void)setupDesktopWidget {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    widgetVisible = ([ud objectForKey:@"OFCWidgetVisible"] == nil) ? YES : [ud boolForKey:@"OFCWidgetVisible"];
    widgetCompact = [ud boolForKey:@"OFCWidgetCompact"];
    widgetPinnedTop = [ud boolForKey:@"OFCWidgetPinned"];

    CGFloat h = widgetCompact ? kWidgetHCompact : kWidgetHExpanded;
    NSRect vis = [[NSScreen mainScreen] visibleFrame];
    CGFloat defX = vis.origin.x + vis.size.width - kWidgetW - 18.0f;
    CGFloat defY = vis.origin.y + vis.size.height - h - 14.0f;
    CGFloat wx = ([ud objectForKey:@"OFCWidgetX"] != nil) ? [ud floatForKey:@"OFCWidgetX"] : defX;
    CGFloat wy = ([ud objectForKey:@"OFCWidgetY"] != nil) ? [ud floatForKey:@"OFCWidgetY"] : defY;

    /* Clamp on-screen in case resolution changed */
    if (wx < vis.origin.x) wx = vis.origin.x + 8.0f;
    if (wx + kWidgetW > vis.origin.x + vis.size.width) wx = vis.origin.x + vis.size.width - kWidgetW - 8.0f;
    if (wy < vis.origin.y) wy = vis.origin.y + 8.0f;
    if (wy + h > vis.origin.y + vis.size.height) wy = vis.origin.y + vis.size.height - h - 8.0f;

    NSRect frame = NSMakeRect(wx, wy, kWidgetW, h);
    widgetWindow = [[OFCDesktopWidgetWindow alloc] initWithContentRect:frame
                                                             styleMask:NSBorderlessWindowMask
                                                               backing:NSBackingStoreBuffered
                                                                 defer:NO];
    [widgetWindow setOpaque:NO];
    [widgetWindow setBackgroundColor:[NSColor clearColor]];
    [widgetWindow setHasShadow:YES];
    [widgetWindow setAcceptsMouseMovedEvents:YES];
    widgetView = [[OFCDesktopWidgetView alloc] initWithFrame:NSMakeRect(0, 0, kWidgetW, h) delegate:self];
    [widgetWindow setContentView:widgetView];
    [self applyWidgetGeometryAndLevel];
}

- (void)applyStatusItemTitle:(NSString *)barTitle dotColor:(NSColor *)dotCol {
    [statusView setTitle:barTitle dotColor:dotCol];
}

- (void)applyUIState {
    NSColor *green = [NSColor colorWithCalibratedRed:0.18 green:0.78 blue:0.32 alpha:1.0];
    NSColor *amber = [NSColor colorWithCalibratedRed:0.95 green:0.65 blue:0.12 alpha:1.0];

    OFCSnapshot s;
    capture_snapshot(&s);
    const char *host_disp = s.mc_host[0] ? s.mc_host : "unconfigured";
    NSString *biosStr = s.bios_installed
        ? [NSString stringWithFormat:@"%s", s.bios_version]
        : @"OFC-BIOS Not Installed (Click for Info)";
    NSString *mcStr;
    if (s.mc_connected) {
        NSString *verPart = s.mc_version[0] ? [NSString stringWithFormat:@" %s", s.mc_version] : @"";
        NSString *rttPart = s.mc_rtt_ms >= 0 ? [NSString stringWithFormat:@" - %d ms", s.mc_rtt_ms] : @"";
        mcStr = [NSString stringWithFormat:@"OFC-Link / MC: Online [%s%@ | %s%@]",
                 host_disp, verPart, s.mc_link_mode, rttPart];
    } else {
        mcStr = [NSString stringWithFormat:@"OFC-Link / MC: Offline (%s:%d)", host_disp, kMcHttpPort];
    }
    NSString *hwStr = [NSString stringWithFormat:@"%s | %dx %u MHz | %llu MB",
                       s.model, s.cpu_count, (unsigned)s.cpu_mhz, (unsigned long long)s.mem_mb];
    NSString *grdStr = s.cpu_temp_valid
        ? [NSString stringWithFormat:@"CPU Max: %.1f C | Thermal Guard: %@", s.cpu_temp_c, s.guard_running ? @"Active" : @"Inactive"]
        : (s.guard_running ? @"CPU Max: -- C | Thermal Guard: Active" : @"CPU Max: -- C | Thermal Guard: Inactive");
    NSString *barTemp = s.cpu_temp_valid ? [NSString stringWithFormat:@"%.0fC", s.cpu_temp_c] : @"--C";
    NSString *barLink = s.mc_connected ? @"MC" : @"OFF";
    NSString *barTitle = [NSString stringWithFormat:@"OFC %@ | %@", barTemp, barLink];

    [self applyStatusItemTitle:barTitle dotColor:(s.mc_connected ? green : amber)];
    [biosItem setTitle:biosStr];
    [biosItem setImage:make_status_dot(s.bios_installed ? green : amber)];
    [mcItem setTitle:mcStr];
    [mcItem setImage:make_status_dot(s.mc_connected ? green : amber)];
    [hwItem setTitle:hwStr];
    [guardItem setTitle:grdStr];
    [guardItem setImage:make_status_dot(s.guard_running ? green : amber)];
    if (statusView) {
        NSString *tip = [NSString stringWithFormat:@"OFC-Companion v2.1.2 | CPUs:%d | OFC-Net:%s",
                         s.card_affinity_online_cpus > 0 ? s.card_affinity_online_cpus : s.cpu_count,
                         s.yt_bridge_up ? "UP" : "STBY"];
        [statusView setToolTip:tip];
    }
    if (widgetView) [widgetView updateSnapshot:&s compact:widgetCompact];
}

- (void)onToggleWidgetVisible:(id)sender {
    (void)sender;
    widgetVisible = !widgetVisible;
    [[NSUserDefaults standardUserDefaults] setBool:widgetVisible forKey:@"OFCWidgetVisible"];
    [[NSUserDefaults standardUserDefaults] synchronize];
    [self applyWidgetGeometryAndLevel];
}
- (void)onHideWidget:(id)sender {
    (void)sender;
    widgetVisible = NO;
    [[NSUserDefaults standardUserDefaults] setBool:NO forKey:@"OFCWidgetVisible"];
    [[NSUserDefaults standardUserDefaults] synchronize];
    [self applyWidgetGeometryAndLevel];
}
- (void)onToggleWidgetCompact:(id)sender {
    (void)sender;
    widgetCompact = !widgetCompact;
    [[NSUserDefaults standardUserDefaults] setBool:widgetCompact forKey:@"OFCWidgetCompact"];
    [[NSUserDefaults standardUserDefaults] synchronize];
    [self applyWidgetGeometryAndLevel];
    [self applyUIState];
}
- (void)onToggleWidgetPin:(id)sender {
    (void)sender;
    widgetPinnedTop = !widgetPinnedTop;
    [[NSUserDefaults standardUserDefaults] setBool:widgetPinnedTop forKey:@"OFCWidgetPinned"];
    [[NSUserDefaults standardUserDefaults] synchronize];
    [self applyWidgetGeometryAndLevel];
}

- (void)onBiosClicked:(id)sender {
    (void)sender;
    OFCSnapshot s;
    capture_snapshot(&s);
    NSAlert *alert = [[NSAlert alloc] init];
    if (s.bios_installed) {
        [alert setMessageText:@"OFC-BIOS Installed"];
        [alert setInformativeText:[NSString stringWithFormat:@"Version: %s\nPath: %s\nNVRAM boot-command: %s (%s)\n\nTelemetry API: http://0.0.0.0:%d/status.json",
                                   s.bios_version, s.bios_path, s.nvram_boot_cmd,
                                   s.nvramrc_armed ? "use-nvramrc?=true" : "stock", kLocalApiPort]];
        [alert addButtonWithTitle:@"OK"];
    } else {
        [alert setMessageText:@"OFC-BIOS Not Detected"];
        [alert setInformativeText:[NSString stringWithFormat:@"No /ofc_boot.fth found.\n\nConnect Ethernet to host Mission Control (%s) to install OFC-BIOS safely.",
                                   s.mc_host]];
        [alert addButtonWithTitle:@"OK"];
    }
    [alert runModal];
    [alert release];
}

- (void)onConfigureHostFromWidget:(id)sender {
    [NSApp activateIgnoringOtherApps:YES];
    [self onConfigureHost:sender];
}

- (void)onConfigureHost:(id)sender {
    (void)sender;
    NSAlert *alert = [[NSAlert alloc] init];
    [alert setMessageText:@"Configure Mission Control Host IP"];
    [alert setInformativeText:@"Enter the IPv4 address of the host running Mission Control:"];
    [alert addButtonWithTitle:@"Save"];
    [alert addButtonWithTitle:@"Cancel"];
    NSTextField *input = [[NSTextField alloc] initWithFrame:NSMakeRect(0, 0, 220, 24)];
    pthread_mutex_lock(&g_state_lock);
    [input setStringValue:[NSString stringWithUTF8String:g_mc_host]];
    pthread_mutex_unlock(&g_state_lock);
    [alert setAccessoryView:input];
    if ([alert runModal] == NSAlertFirstButtonReturn) {
        NSString *trimmed = [[input stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        const char *val = [trimmed UTF8String];
        struct in_addr ina;
        if (val && strlen(val) > 0 && strlen(val) < 60 && inet_aton(val, &ina) && is_allowed_lan_ip(ina.s_addr)) {
            pthread_mutex_lock(&g_state_lock);
            copy_str(g_mc_host, sizeof(g_mc_host), val);
            pthread_mutex_unlock(&g_state_lock);
            [[NSUserDefaults standardUserDefaults] setObject:trimmed forKey:@"OFCMissionControlHost"];
            [[NSUserDefaults standardUserDefaults] synchronize];
            [self applyUIState];
            [NSThread detachNewThreadSelector:@selector(bgManualRefresh) toTarget:self withObject:nil];
        } else if (val && strlen(val) > 0) {
            [self showInfoAlert:@"Invalid Mission Control IP"
                           body:@"Enter a valid LAN/RFC1918 IPv4 address (e.g. 192.168.x.x, 10.x.x.x, 172.16.x.x, or 127.0.0.1)."];
        }
    }
    [input release];
    [alert release];
}

- (void)onRefresh:(id)sender {
    (void)sender;
    [NSThread detachNewThreadSelector:@selector(bgManualRefresh) toTarget:self withObject:nil];
}

- (void)bgManualRefresh {
    NSAutoreleasePool *p = [[NSAutoreleasePool alloc] init];
    read_sysctl_info();
    detect_ofc_bios();
    read_silicon_and_cooling_iokit();
    read_ofc_link_local_iokit();
    probe_mc_link();
    [self performSelectorOnMainThread:@selector(applyUIState) withObject:nil waitUntilDone:NO];
    [p release];
}

- (void)showInfoAlert:(NSString *)title body:(NSString *)body {
    NSAlert *alert = [[NSAlert alloc] init];
    [alert setMessageText:title];
    [alert setInformativeText:body];
    [alert addButtonWithTitle:@"OK"];
    [alert runModal];
    [alert release];
}

- (BOOL)isEulaAccepted {
    return [[NSUserDefaults standardUserDefaults] boolForKey:@"OFCEulaAcceptedV2"]
        || [[NSFileManager defaultManager] fileExistsAtPath:@"/etc/ofc_eula_accepted"];
}

- (BOOL)presentEulaModal:(BOOL)allowDeclineQuit {
    NSAlert *alert = [[NSAlert alloc] init];
    [alert setMessageText:@"OFC Experimental Software & Risk Notice"];
    [alert setInformativeText:
        @"OFC (10.8.5 OFC v2 RC1) is experimental community software provided with zero guarantees of stability, compatibility, or suitability.\n\n"
         "Use strictly at your own risk. Modifying Open Firmware, CPU clocks, cooling controls, or kernel extensions carries hardware and data risk on vintage PowerPC Macs.\n\n"
         "Diagnostic and bug-report helpers perform best-effort local redaction only, with zero guarantee that all personal or machine-specific details are removed. Always review files before sharing."];
    [alert addButtonWithTitle:allowDeclineQuit ? @"Accept & Continue" : @"OK"];
    if (allowDeclineQuit) [alert addButtonWithTitle:@"Decline & Quit"];
    NSInteger resp = [alert runModal];
    [alert release];
    if (allowDeclineQuit) {
        if (resp == NSAlertFirstButtonReturn) {
            [[NSUserDefaults standardUserDefaults] setBool:YES forKey:@"OFCEulaAcceptedV2"];
            [[NSUserDefaults standardUserDefaults] synchronize];
            return YES;
        }
        g_api_stop = 1;
        [NSApp terminate:nil];
        return NO;
    }
    return YES;
}

- (void)deferredFirstLaunchEula {
    if (![self isEulaAccepted]) [self presentEulaModal:YES];
}

- (void)onViewEula:(id)sender { (void)sender; [self presentEulaModal:NO]; }

- (void)onBugReportStub:(id)sender {
    (void)sender;
    if (![self isEulaAccepted] && ![self presentEulaModal:YES]) return;
    [self showInfoAlert:@"Submit Bug Report (RC2)"
                   body:@"The Bug Report submission backend is stubbed for RC2.\n\nUse local diagnostics in ~/Desktop/OFC Tools/Debug & Diagnostics/ during RC1 testing. Review files before sharing (best-effort scrubbing only)."];
}

- (void)onRomUploadStub:(id)sender {
    (void)sender;
    if (![self isEulaAccepted] && ![self presentEulaModal:YES]) return;
    [self showInfoAlert:@"Upload ROM Dump (RC2)"
                   body:@"The ROM dump uploader is stubbed for RC2 and will require explicit opt-in consent. Raw dumps include serial, MAC, and VPD bytes."];
}

- (void)onStoreParked:(id)sender {
    (void)sender;
    [self showInfoAlert:@"OFC-Store (Parked for RC2)"
                   body:@"OFC-Store is parked until RC2. Use bundled tools in ~/Desktop/OFC Tools or MacPorts during RC1."];
}

- (void)onSyncWallpaper:(id)sender {
    (void)sender;
    NSString *wp = @"/Users/Shared/OFC Tools/Apps & Visuals/ofc_desktop_wallpaper_v1.jpg";
    if (![[NSFileManager defaultManager] fileExistsAtPath:wp]) {
        [self showInfoAlert:@"OFC Wallpaper Not Found"
                       body:@"Expected wallpaper at:\n/Users/Shared/OFC Tools/Apps & Visuals/ofc_desktop_wallpaper_v1.jpg"];
        return;
    }
    NSWorkspace *ws = [NSWorkspace sharedWorkspace];
    NSScreen *scr = [NSScreen mainScreen];
    NSError *err = nil;
    if ([ws respondsToSelector:@selector(setDesktopImageURL:forScreen:options:error:)] && scr) {
        [ws setDesktopImageURL:[NSURL fileURLWithPath:wp] forScreen:scr options:[NSDictionary dictionary] error:&err];
    }
}

- (void)onToggleCoolingSilent:(id)sender {
    (void)sender;
    NSString *lockPath = @"/tmp/ofc_lock_125ghz";
    NSFileManager *fm = [NSFileManager defaultManager];
    if ([fm fileExistsAtPath:lockPath]) {
        [fm removeItemAtPath:lockPath error:nil];
    } else if (![fm fileExistsAtPath:@"/etc/ofc_lock_125ghz"]) {
        [fm createFileAtPath:lockPath contents:[NSData data] attributes:nil];
    }
    int locked = ([fm fileExistsAtPath:lockPath] || [fm fileExistsAtPath:@"/etc/ofc_lock_125ghz"]);
    pthread_mutex_lock(&g_state_lock);
    g_clock_locked_125 = locked;
    pthread_mutex_unlock(&g_state_lock);
    [self applyUIState];
}

- (void)onToggleCooling:(id)sender {
    (void)sender;
    NSString *lockPath = @"/tmp/ofc_lock_125ghz";
    NSString *etcLockPath = @"/etc/ofc_lock_125ghz";
    NSFileManager *fm = [NSFileManager defaultManager];
    if ([fm fileExistsAtPath:lockPath]) {
        [fm removeItemAtPath:lockPath error:nil];
        if ([fm fileExistsAtPath:etcLockPath]) {
            [self showInfoAlert:@"Persistent 1.25 GHz Lock Active"
                           body:@"Removed /tmp/ofc_lock_125ghz, but /etc/ofc_lock_125ghz still exists (remove with sudo rm /etc/ofc_lock_125ghz to resume adaptive scaling)."];
        } else {
            [self showInfoAlert:@"Thermal Guard: Adaptive Mode"
                           body:@"Removed /tmp/ofc_lock_125ghz. Adaptive 80/64 C scaling resumes on the next guard poll."];
        }
    } else if ([fm fileExistsAtPath:etcLockPath]) {
        [self showInfoAlert:@"Persistent 1.25 GHz Lock Active"
                       body:@"/etc/ofc_lock_125ghz is set. Remove it with sudo rm /etc/ofc_lock_125ghz to resume adaptive scaling."];
    } else {
        [fm createFileAtPath:lockPath contents:[NSData data] attributes:nil];
        [self showInfoAlert:@"Thermal Guard: Quiet 1.25 GHz Lock"
                       body:@"Created /tmp/ofc_lock_125ghz. Holding 1.25 GHz until toggled off."];
    }
    [self bgManualRefresh];
}

- (void)onQuit:(id)sender { (void)sender; g_api_stop = 1; [NSApp terminate:nil]; }

- (void)applicationDidFinishLaunching:(NSNotification *)note {
    (void)note;
    g_delegate = self;
    NSString *saved = [[NSUserDefaults standardUserDefaults] stringForKey:@"OFCMissionControlHost"];
    if (saved && [saved length] > 0) {
        pthread_mutex_lock(&g_state_lock);
        copy_str(g_mc_host, sizeof(g_mc_host), [saved UTF8String]);
        pthread_mutex_unlock(&g_state_lock);
    }
    read_sysctl_info();
    detect_ofc_bios();
    read_silicon_and_cooling_iokit();
    read_ofc_link_local_iokit();

    statusItem = [[[NSStatusBar systemStatusBar] statusItemWithLength:128.0f] retain];
    statusView = [[OFCStatusView alloc] initWithFrame:NSMakeRect(0, 0, 128.0f, 22.0f) statusItem:statusItem];
    [statusItem setView:statusView];
    [statusView setTitle:@"OFC --C | OFF" dotColor:[NSColor colorWithCalibratedRed:0.95 green:0.65 blue:0.12 alpha:1.0]];

    menu = [[NSMenu alloc] initWithTitle:@"OFC-Companion"];
    biosItem  = [[NSMenuItem alloc] initWithTitle:@"OFC-BIOS: checking..." action:@selector(onBiosClicked:) keyEquivalent:@""];
    mcItem    = [[NSMenuItem alloc] initWithTitle:@"Mission Control: checking..." action:@selector(onConfigureHost:) keyEquivalent:@""];
    hwItem    = [[NSMenuItem alloc] initWithTitle:@"Hardware: checking..." action:nil keyEquivalent:@""];
    guardItem = [[NSMenuItem alloc] initWithTitle:@"Thermal Guard: checking..." action:nil keyEquivalent:@""];
    [biosItem setTarget:self];
    [mcItem setTarget:self];
    [menu addItem:biosItem];
    [menu addItem:mcItem];
    [menu addItem:[NSMenuItem separatorItem]];
    [menu addItem:hwItem];
    [menu addItem:guardItem];
    [menu addItem:[NSMenuItem separatorItem]];

    widgetVisItem = [[[NSMenuItem alloc] initWithTitle:@"Hide Desktop Widget" action:@selector(onToggleWidgetVisible:) keyEquivalent:@"w"] retain];
    [widgetVisItem setTarget:self]; [menu addItem:widgetVisItem];
    widgetCompactItem = [[[NSMenuItem alloc] initWithTitle:@"Compact Desktop Widget" action:@selector(onToggleWidgetCompact:) keyEquivalent:@""] retain];
    [widgetCompactItem setTarget:self]; [menu addItem:widgetCompactItem];
    widgetPinItem = [[[NSMenuItem alloc] initWithTitle:@"Pin Widget Above Windows" action:@selector(onToggleWidgetPin:) keyEquivalent:@""] retain];
    [widgetPinItem setTarget:self]; [menu addItem:widgetPinItem];
    [menu addItem:[NSMenuItem separatorItem]];

    NSMenuItem *cfg = [[[NSMenuItem alloc] initWithTitle:@"Set Mission Control Host IP..." action:@selector(onConfigureHost:) keyEquivalent:@""] autorelease];
    [cfg setTarget:self]; [menu addItem:cfg];
    NSMenuItem *ref = [[[NSMenuItem alloc] initWithTitle:@"Refresh Telemetry" action:@selector(onRefresh:) keyEquivalent:@"r"] autorelease];
    [ref setTarget:self]; [menu addItem:ref];
    [menu addItem:[NSMenuItem separatorItem]];
    NSMenuItem *cool = [[[NSMenuItem alloc] initWithTitle:@"Toggle Quiet (1.25 GHz) / Adaptive" action:@selector(onToggleCooling:) keyEquivalent:@""] autorelease];
    [cool setTarget:self]; [menu addItem:cool];
    NSMenuItem *wall = [[[NSMenuItem alloc] initWithTitle:@"Sync OFC Wallpaper" action:@selector(onSyncWallpaper:) keyEquivalent:@""] autorelease];
    [wall setTarget:self]; [menu addItem:wall];
    NSMenuItem *bug = [[[NSMenuItem alloc] initWithTitle:@"Submit Bug Report (RC2 Stub)..." action:@selector(onBugReportStub:) keyEquivalent:@""] autorelease];
    [bug setTarget:self]; [menu addItem:bug];
    NSMenuItem *rom = [[[NSMenuItem alloc] initWithTitle:@"Upload ROM Dump (RC2 Stub)..." action:@selector(onRomUploadStub:) keyEquivalent:@""] autorelease];
    [rom setTarget:self]; [menu addItem:rom];
    NSMenuItem *sto = [[[NSMenuItem alloc] initWithTitle:@"Open OFC-Store (Parked - RC2)" action:@selector(onStoreParked:) keyEquivalent:@""] autorelease];
    [sto setTarget:self]; [menu addItem:sto];
    NSMenuItem *eula = [[[NSMenuItem alloc] initWithTitle:@"View EULA & Risk Notice..." action:@selector(onViewEula:) keyEquivalent:@""] autorelease];
    [eula setTarget:self]; [menu addItem:eula];
    [menu addItem:[NSMenuItem separatorItem]];
    NSMenuItem *q = [[[NSMenuItem alloc] initWithTitle:@"Quit OFC-Companion" action:@selector(onQuit:) keyEquivalent:@"q"] autorelease];
    [q setTarget:self]; [menu addItem:q];

    [statusItem setMenu:menu];
    [self setupDesktopWidget];
    [self applyUIState];

    pthread_create(&apiThread, NULL, local_api_thread, NULL);
    pthread_create(&hbThread, NULL, heartbeat_worker_thread, NULL);
    [self performSelector:@selector(deferredFirstLaunchEula) withObject:nil afterDelay:0.5];
}

- (void)applicationWillTerminate:(NSNotification *)note {
    (void)note;
    g_api_stop = 1;
}

@end

static int check_vault_ofcv_file(const char *path) {
    struct stat vst;
    if (stat(path, &vst) != 0 || vst.st_size < 4096) return 0;
    FILE *vf = fopen(path, "rb");
    if (!vf) return 0;
    unsigned char magic[4] = {0};
    int ok = (fread(magic, 1, 4, vf) == 4 && memcmp(magic, "OFCV", 4) == 0);
    fclose(vf);
    return ok;
}

static int run_doctor_cli(void) {
    read_sysctl_info();
    detect_ofc_bios();
    read_silicon_and_cooling_iokit();
    read_ofc_link_local_iokit();
    OFCSnapshot s;
    capture_snapshot(&s);

    int bios_ok = s.bios_installed ? 1 : 0;
    int yt_health_ok = s.yt_bridge_up ? 1 : 0;
    int ytdlp_ok = s.ytdlp_ok ? 1 : 0;
    int guard_ok = s.guard_running ? 1 : 0;
    int temp_ok = (s.cpu_temp_valid && s.cpu_temp_c > 0.0 && s.cpu_temp_c < 130.0) ? 1 : 0;

    int launchd_clean = 1;
    FILE *lf = fopen("/etc/launchd.conf", "r");
    if (lf) {
        char line[512];
        while (fgets(line, sizeof(line), lf) != NULL) {
            if (strstr(line, "X64_PCACHE_SYNC") != NULL) {
                launchd_clean = 0;
                break;
            }
        }
        fclose(lf);
    }

    int vault_ok = check_vault_ofcv_file("/ofc_dumps.vault");
    if (!vault_ok) {
        DIR *dir = opendir("/Volumes");
        if (dir) {
            struct dirent *ent;
            while (!vault_ok && (ent = readdir(dir)) != NULL) {
                if (ent->d_name[0] == '.') continue;
                char cand[256];
                snprintf(cand, sizeof(cand), "/Volumes/%s/ofc_dumps.vault", ent->d_name);
                vault_ok = check_vault_ofcv_file(cand);
            }
            closedir(dir);
        }
    }

    int writecfg_ok =
        (access("/Library/LaunchDaemons/com.apple.systempreferences.writeconfig.plist", F_OK) == 0 ||
         access("/System/Library/LaunchDaemons/com.apple.systempreferences.writeconfig.plist", F_OK) == 0) ? 1 : 0;

    int icloud_ok = 0;
    CFPropertyListRef cv = CFPreferencesCopyValue(
        CFSTR("ClientValidationEnabled"), CFSTR("com.apple.AOSKit"),
        kCFPreferencesAnyUser, kCFPreferencesCurrentHost);
    if (cv) {
        if (CFGetTypeID(cv) == CFBooleanGetTypeID() && !CFBooleanGetValue((CFBooleanRef)cv)) {
            icloud_ok = 1;
        }
        CFRelease(cv);
    }

    char failed[512];
    size_t foff = 0;
    int any_fail = 0;
    const char *names[7] = {
        "ofc_boot_fth", "yt_bridge_health", "ytdlp_ok",
        "thermal_guard_running", "cpu_temp_readable",
        "launchd_conf_clean", "vault_ofcv_valid"
    };
    int vals[7] = { bios_ok, yt_health_ok, ytdlp_ok, guard_ok, temp_ok, launchd_clean, vault_ok };
    for (int i = 0; i < 7; i++) {
        if (!vals[i]) {
            foff += (size_t)snprintf(failed + foff, sizeof(failed) - foff,
                                     "%s\"%s\"", any_fail ? "," : "", names[i]);
            any_fail = 1;
        }
    }
    if (!writecfg_ok) {
        foff += (size_t)snprintf(failed + foff, sizeof(failed) - foff,
                                 "%s\"sharing_writeconfig_ok\"", any_fail ? "," : "");
        any_fail = 1;
    }
    if (!icloud_ok) {
        foff += (size_t)snprintf(failed + foff, sizeof(failed) - foff,
                                 "%s\"icloud_xpc_gate_ok\"", any_fail ? "," : "");
        any_fail = 1;
    }
    if (!any_fail) failed[0] = '\0';

    char ytdlp_ver_e[128];
    json_escape(s.ytdlp_version, ytdlp_ver_e, sizeof(ytdlp_ver_e));
    char cpu_t[24], amb_t[24];
    if (s.cpu_temp_valid) snprintf(cpu_t, sizeof(cpu_t), "%.1f", s.cpu_temp_c);
    else snprintf(cpu_t, sizeof(cpu_t), "null");
    if (s.amb_valid) snprintf(amb_t, sizeof(amb_t), "%.1f", s.amb_temp_c);
    else snprintf(amb_t, sizeof(amb_t), "null");

    printf("{\"ok\":%s,\"version\":\"2.1.2\",\"checks\":{"
           "\"ofc_boot_fth\":%s,\"yt_bridge_health\":%s,\"ytdlp_ok\":%s,"
           "\"ytdlp_version\":\"%s\",\"card_affinity_online_cpus\":%d,"
           "\"thermal_guard_running\":%s,\"cpu_temp_readable\":%s,"
           "\"cpu_temp_c\":%s,\"amb_temp_c\":%s,"
           "\"launchd_conf_clean\":%s,\"vault_ofcv_valid\":%s,"
           "\"sharing_writeconfig_ok\":%s,\"icloud_xpc_gate_ok\":%s},\"failed\":[%s]}\n",
           any_fail ? "false" : "true",
           bios_ok ? "true" : "false", yt_health_ok ? "true" : "false", ytdlp_ok ? "true" : "false",
           ytdlp_ver_e, s.card_affinity_online_cpus,
           guard_ok ? "true" : "false", temp_ok ? "true" : "false",
           cpu_t, amb_t,
           launchd_clean ? "true" : "false", vault_ok ? "true" : "false",
           writecfg_ok ? "true" : "false", icloud_ok ? "true" : "false", failed);
    fflush(stdout);
    return any_fail ? 1 : 0;
}

int main(int argc, char *argv[]) {
    signal(SIGPIPE, SIG_IGN);
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--doctor") == 0) {
            return run_doctor_cli();
        }
    }
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    NSApplication *app = [NSApplication sharedApplication];
    OFCCompanionDelegate *del = [[OFCCompanionDelegate alloc] init];
    [app setDelegate:del];
    [app run];
    [del release];
    [pool release];
    return 0;
}
