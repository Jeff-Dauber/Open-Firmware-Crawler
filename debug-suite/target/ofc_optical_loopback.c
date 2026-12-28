/*
 * ofc_optical_loopback.c — Native PPC32 CoreAudio Optical S/PDIF Loopback,
 * A/V Sync, Passive Monitor, and Screen-Hash Diagnostic Tool for OS X 10.8.5 OFC.
 *
 * Cross-compile (WSL2, MacOSX10.5.sdk target, Darwin 12.5 runtime):
 *   powerpc-apple-darwin10-gcc -std=gnu99 -O2 -mcpu=7450 -mtune=970 -maltivec \
 *     -isysroot /root/ofc_ppc_sysroot/Developer_PPC/SDKs/MacOSX10.5.sdk \
 *     -mmacosx-version-min=10.5 \
 *     tools/ofc_optical_loopback.c -o ofc_optical_loopback \
 *     -framework CoreAudio -framework AudioToolbox \
 *     -framework ApplicationServices -framework CoreFoundation -lm
 *
 * Modes (all emit clean JSON to stdout):
 *   --probe
 *   --loopback-test [--seconds 5] [--rate 44100|48000] [--restore-route] [--force-spdf-route] [--force-rate]
 *   --av-sync [--seconds 12] [--roi x,y,w,h] [--rate 44100|48000] [--force-rate]
 *   --monitor [--seconds N] [--interval 10] [--out path.json] [--rate 44100|48000] [--force-rate]
 *   --screen-hash [--roi x,y,w,h] [--out path.png]
 *   --help
 */

#include <CoreAudio/CoreAudio.h>
#include <AudioToolbox/AudioToolbox.h>
#include <ApplicationServices/ApplicationServices.h>
#include <CoreFoundation/CoreFoundation.h>

#include <dlfcn.h>
#include <errno.h>
#include <math.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <mach/mach_time.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define OFC_OPTICAL_VERSION "1.0.0"

#define FCC_SPDF 0x73706466U /* 'spdf' */
#define FCC_ISPK 0x6973706bU /* 'ispk' */
#define FCC_EXT  0x65787420U /* 'ext ' */
#define FCC_INT  0x696e7420U /* 'int ' */

/* ------------------------------------------------------------------------- */
/* Utilities: signals, time, fourcc, JSON escaping                           */
/* ------------------------------------------------------------------------- */

static volatile sig_atomic_t g_stop = 0;

static void on_stop_signal(int sig) {
    (void)sig;
    g_stop = 1;
}

static mach_timebase_info_data_t g_tb = {0, 0};

static double host_to_ms(uint64_t ht) {
    if (g_tb.denom == 0) {
        mach_timebase_info(&g_tb);
    }
    return ((double)ht * (double)g_tb.numer / (double)g_tb.denom) / 1000000.0;
}

static uint64_t now_host_ticks(void) {
    return mach_absolute_time();
}

static void fourcc_to_str(UInt32 code, char out[5]) {
    out[0] = (char)((code >> 24) & 0xFF);
    out[1] = (char)((code >> 16) & 0xFF);
    out[2] = (char)((code >> 8) & 0xFF);
    out[3] = (char)(code & 0xFF);
    for (int i = 0; i < 4; i++) {
        unsigned char c = (unsigned char)out[i];
        if (c < 0x20 || c > 0x7E) out[i] = '?';
    }
    out[4] = '\0';
}

static void json_print_escaped(FILE *fp, const char *s) {
    fputc('"', fp);
    if (s) {
        for (const unsigned char *p = (const unsigned char *)s; *p; p++) {
            if (*p == '"') fputs("\\\"", fp);
            else if (*p == '\\') fputs("\\\\", fp);
            else if (*p == '\n') fputs("\\n", fp);
            else if (*p == '\r') fputs("\\r", fp);
            else if (*p == '\t') fputs("\\t", fp);
            else if (*p < 0x20) fprintf(fp, "\\u%04x", (unsigned)*p);
            else fputc((int)*p, fp);
        }
    }
    fputc('"', fp);
}

static double sanitize_finite(double v) {
    if (!isfinite(v)) return 0.0;
    return v;
}

static void json_print_double(FILE *fp, double v, int prec) {
    fprintf(fp, "%.*f", prec, sanitize_finite(v));
}

static int parse_roi(const char *arg, int *x, int *y, int *w, int *h) {
    if (!arg || !*arg) return 0;
    char *end = NULL;
    long lx = strtol(arg, &end, 10);
    if (!end || *end != ',') return 0;
    long ly = strtol(end + 1, &end, 10);
    if (!end || *end != ',') return 0;
    long lw = strtol(end + 1, &end, 10);
    if (!end || *end != ',') return 0;
    long lh = strtol(end + 1, &end, 10);
    if (!end || *end != '\0') return 0;
    if (lw <= 0 || lh <= 0 || lw > 8192 || lh > 8192) return 0;
    *x = (int)lx;
    *y = (int)ly;
    *w = (int)lw;
    *h = (int)lh;
    return 1;
}

static void cfstring_to_utf8(CFStringRef s, char *buf, size_t cap) {
    if (!buf || cap == 0) return;
    buf[0] = '\0';
    if (!s) return;
    if (!CFStringGetCString(s, buf, (CFIndex)cap, kCFStringEncodingUTF8)) {
        CFIndex len = CFStringGetLength(s);
        if (len > (CFIndex)(cap - 1)) len = (CFIndex)(cap - 1);
        CFStringGetBytes(s, CFRangeMake(0, len), kCFStringEncodingASCII,
                         '?', false, (UInt8 *)buf, (CFIndex)(cap - 1), NULL);
        buf[len] = '\0';
    }
}

static int str_contains_ci(const char *hay, const char *needle) {
    if (!hay || !needle || !*needle) return 0;
    size_t nlen = strlen(needle);
    for (const char *p = hay; *p; p++) {
        size_t i = 0;
        while (i < nlen && p[i]) {
            unsigned char a = (unsigned char)p[i];
            unsigned char b = (unsigned char)needle[i];
            if (a >= 'A' && a <= 'Z') a = (unsigned char)(a + 32);
            if (b >= 'A' && b <= 'Z') b = (unsigned char)(b + 32);
            if (a != b) break;
            i++;
        }
        if (i == nlen) return 1;
    }
    return 0;
}

/* ------------------------------------------------------------------------- */
/* CoreAudio HAL helpers                                                     */
/* ------------------------------------------------------------------------- */

static OSStatus ca_get_device_name(AudioObjectID dev, char *buf, size_t cap) {
    buf[0] = '\0';
    AudioObjectPropertyAddress addr = {
        kAudioObjectPropertyName,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMaster
    };
    CFStringRef name = NULL;
    UInt32 sz = sizeof(name);
    OSStatus err = AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, &name);
    if (err == noErr && name) {
        cfstring_to_utf8(name, buf, cap);
        CFRelease(name);
        return noErr;
    }
    addr.mSelector = kAudioDevicePropertyDeviceNameCFString;
    name = NULL;
    sz = sizeof(name);
    err = AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, &name);
    if (err == noErr && name) {
        cfstring_to_utf8(name, buf, cap);
        CFRelease(name);
        return noErr;
    }
    return err;
}

static int ca_get_channel_count(AudioDeviceID dev, AudioObjectPropertyScope scope) {
    AudioObjectPropertyAddress addr = {
        kAudioDevicePropertyStreamConfiguration,
        scope,
        kAudioObjectPropertyElementMaster
    };
    UInt32 sz = 0;
    if (AudioObjectGetPropertyDataSize(dev, &addr, 0, NULL, &sz) != noErr || sz < sizeof(AudioBufferList)) {
        return 0;
    }
    AudioBufferList *abl = (AudioBufferList *)malloc(sz);
    if (!abl) return 0;
    int total = 0;
    if (AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, abl) == noErr) {
        for (UInt32 i = 0; i < abl->mNumberBuffers; i++) {
            total += (int)abl->mBuffers[i].mNumberChannels;
        }
    }
    free(abl);
    return total;
}

static OSStatus ca_get_default_device(int is_input, AudioDeviceID *out_dev) {
    AudioObjectPropertyAddress addr = {
        is_input ? kAudioHardwarePropertyDefaultInputDevice : kAudioHardwarePropertyDefaultOutputDevice,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMaster
    };
    UInt32 sz = sizeof(AudioDeviceID);
    *out_dev = kAudioDeviceUnknown;
    return AudioObjectGetPropertyData(kAudioObjectSystemObject, &addr, 0, NULL, &sz, out_dev);
}

static OSStatus ca_get_all_devices(AudioDeviceID **out_devs, UInt32 *out_count) {
    *out_devs = NULL;
    *out_count = 0;
    AudioObjectPropertyAddress addr = {
        kAudioHardwarePropertyDevices,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMaster
    };
    UInt32 sz = 0;
    OSStatus err = AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &addr, 0, NULL, &sz);
    if (err != noErr || sz == 0) return err;
    UInt32 count = sz / sizeof(AudioDeviceID);
    AudioDeviceID *devs = (AudioDeviceID *)malloc(sz);
    if (!devs) return -1;
    err = AudioObjectGetPropertyData(kAudioObjectSystemObject, &addr, 0, NULL, &sz, devs);
    if (err != noErr) {
        free(devs);
        return err;
    }
    *out_devs = devs;
    *out_count = count;
    return noErr;
}

static int ca_get_u32(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, AudioObjectPropertyElement elem,
                      UInt32 *out_val) {
    AudioObjectPropertyAddress addr = {sel, scope, elem};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    UInt32 sz = sizeof(UInt32);
    *out_val = 0;
    return AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, out_val) == noErr;
}

static int ca_set_u32(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, AudioObjectPropertyElement elem,
                      UInt32 val) {
    AudioObjectPropertyAddress addr = {sel, scope, elem};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    Boolean settable = false;
    if (AudioObjectIsPropertySettable(dev, &addr, &settable) != noErr || !settable) return 0;
    return AudioObjectSetPropertyData(dev, &addr, 0, NULL, sizeof(UInt32), &val) == noErr;
}

static int ca_get_f32(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, AudioObjectPropertyElement elem,
                      Float32 *out_val) {
    AudioObjectPropertyAddress addr = {sel, scope, elem};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    UInt32 sz = sizeof(Float32);
    *out_val = 0.0f;
    return AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, out_val) == noErr;
}

static int ca_set_f32(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, AudioObjectPropertyElement elem,
                      Float32 val) {
    AudioObjectPropertyAddress addr = {sel, scope, elem};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    Boolean settable = false;
    if (AudioObjectIsPropertySettable(dev, &addr, &settable) != noErr || !settable) return 0;
    return AudioObjectSetPropertyData(dev, &addr, 0, NULL, sizeof(Float32), &val) == noErr;
}

static int ca_get_f64(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, Float64 *out_val) {
    AudioObjectPropertyAddress addr = {sel, scope, kAudioObjectPropertyElementMaster};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    UInt32 sz = sizeof(Float64);
    *out_val = 0.0;
    return AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, out_val) == noErr;
}

static int ca_set_f64(AudioDeviceID dev, AudioObjectPropertySelector sel,
                      AudioObjectPropertyScope scope, Float64 val) {
    AudioObjectPropertyAddress addr = {sel, scope, kAudioObjectPropertyElementMaster};
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    Boolean settable = false;
    if (AudioObjectIsPropertySettable(dev, &addr, &settable) != noErr || !settable) return 0;
    return AudioObjectSetPropertyData(dev, &addr, 0, NULL, sizeof(Float64), &val) == noErr;
}

static void ca_get_source_name(AudioDeviceID dev, AudioObjectPropertyScope scope,
                               int is_clock, UInt32 src_id, char *buf, size_t cap) {
    buf[0] = '\0';
    CFStringRef name = NULL;
    AudioValueTranslation tr;
    tr.mInputData = &src_id;
    tr.mInputDataSize = sizeof(src_id);
    tr.mOutputData = &name;
    tr.mOutputDataSize = sizeof(name);
    AudioObjectPropertyAddress addr = {
        is_clock ? kAudioDevicePropertyClockSourceNameForIDCFString
                 : kAudioDevicePropertyDataSourceNameForIDCFString,
        scope,
        kAudioObjectPropertyElementMaster
    };
    UInt32 sz = sizeof(tr);
    if (AudioObjectHasProperty(dev, &addr) &&
        AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, &tr) == noErr && name) {
        cfstring_to_utf8(name, buf, cap);
        CFRelease(name);
        return;
    }
    fourcc_to_str(src_id, buf);
}

static int ca_get_source_ids(AudioDeviceID dev, AudioObjectPropertyScope scope,
                             int is_clock, UInt32 **out_ids, UInt32 *out_count) {
    *out_ids = NULL;
    *out_count = 0;
    AudioObjectPropertyAddress addr = {
        is_clock ? kAudioDevicePropertyClockSources : kAudioDevicePropertyDataSources,
        scope,
        kAudioObjectPropertyElementMaster
    };
    if (!AudioObjectHasProperty(dev, &addr)) return 0;
    UInt32 sz = 0;
    if (AudioObjectGetPropertyDataSize(dev, &addr, 0, NULL, &sz) != noErr || sz < sizeof(UInt32)) {
        return 0;
    }
    UInt32 *ids = (UInt32 *)malloc(sz);
    if (!ids) return 0;
    if (AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, ids) != noErr) {
        free(ids);
        return 0;
    }
    *out_ids = ids;
    *out_count = sz / sizeof(UInt32);
    return 1;
}

static int ca_get_stream_asbd(AudioDeviceID dev, AudioObjectPropertyScope scope,
                              AudioStreamBasicDescription *out_asbd) {
    memset(out_asbd, 0, sizeof(*out_asbd));
    AudioObjectPropertyAddress addr = {
        kAudioDevicePropertyStreamFormat,
        scope,
        kAudioObjectPropertyElementMaster
    };
    UInt32 sz = sizeof(*out_asbd);
    if (AudioObjectHasProperty(dev, &addr) &&
        AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, out_asbd) == noErr) {
        return 1;
    }
    /* Fallback: query first AudioStream on the device for this scope. */
    AudioObjectPropertyAddress saddr = {
        kAudioDevicePropertyStreams,
        scope,
        kAudioObjectPropertyElementMaster
    };
    UInt32 ssz = 0;
    if (AudioObjectGetPropertyDataSize(dev, &saddr, 0, NULL, &ssz) == noErr && ssz >= sizeof(AudioStreamID)) {
        AudioStreamID *streams = (AudioStreamID *)malloc(ssz);
        if (streams) {
            if (AudioObjectGetPropertyData(dev, &saddr, 0, NULL, &ssz, streams) == noErr && ssz >= sizeof(AudioStreamID)) {
                AudioObjectPropertyAddress faddr = {
                    kAudioStreamPropertyVirtualFormat,
                    kAudioObjectPropertyScopeGlobal,
                    kAudioObjectPropertyElementMaster
                };
                sz = sizeof(*out_asbd);
                if (AudioObjectGetPropertyData(streams[0], &faddr, 0, NULL, &sz, out_asbd) == noErr) {
                    free(streams);
                    return 1;
                }
                faddr.mSelector = kAudioStreamPropertyPhysicalFormat;
                sz = sizeof(*out_asbd);
                if (AudioObjectGetPropertyData(streams[0], &faddr, 0, NULL, &sz, out_asbd) == noErr) {
                    free(streams);
                    return 1;
                }
            }
            free(streams);
        }
    }
    return 0;
}

static void json_print_asbd(FILE *fp, const AudioStreamBasicDescription *a) {
    char fmt[5];
    fourcc_to_str(a->mFormatID, fmt);
    fprintf(fp,
        "{\"sample_rate\":%.1f,\"format_id\":\"%s\",\"format_flags\":\"0x%08x\","
        "\"bytes_per_packet\":%u,\"frames_per_packet\":%u,\"bytes_per_frame\":%u,"
        "\"channels_per_frame\":%u,\"bits_per_channel\":%u,\"is_non_interleaved\":%s,"
        "\"is_float\":%s,\"is_signed_int\":%s,\"is_big_endian\":%s}",
        sanitize_finite(a->mSampleRate),
        fmt,
        (unsigned)a->mFormatFlags,
        (unsigned)a->mBytesPerPacket,
        (unsigned)a->mFramesPerPacket,
        (unsigned)a->mBytesPerFrame,
        (unsigned)a->mChannelsPerFrame,
        (unsigned)a->mBitsPerChannel,
        (a->mFormatFlags & kAudioFormatFlagIsNonInterleaved) ? "true" : "false",
        (a->mFormatFlags & kAudioFormatFlagIsFloat) ? "true" : "false",
        (a->mFormatFlags & kAudioFormatFlagIsSignedInteger) ? "true" : "false",
        (a->mFormatFlags & kAudioFormatFlagIsBigEndian) ? "true" : "false");
}

static int ca_get_volume(AudioDeviceID dev, AudioObjectPropertyScope scope, Float32 *out_vol) {
    if (ca_get_f32(dev, kAudioDevicePropertyVolumeScalar, scope, 0, out_vol)) return 1;
    if (ca_get_f32(dev, kAudioDevicePropertyVolumeScalar, scope, 1, out_vol)) return 1;
    return 0;
}

static int ca_set_volume(AudioDeviceID dev, AudioObjectPropertyScope scope, Float32 vol) {
    int ok = 0;
    if (ca_set_f32(dev, kAudioDevicePropertyVolumeScalar, scope, 0, vol)) ok = 1;
    if (ca_set_f32(dev, kAudioDevicePropertyVolumeScalar, scope, 1, vol)) ok = 1;
    if (ca_set_f32(dev, kAudioDevicePropertyVolumeScalar, scope, 2, vol)) ok = 1;
    return ok;
}

static int ca_get_mute(AudioDeviceID dev, AudioObjectPropertyScope scope, UInt32 *out_mute) {
    if (ca_get_u32(dev, kAudioDevicePropertyMute, scope, 0, out_mute)) return 1;
    if (ca_get_u32(dev, kAudioDevicePropertyMute, scope, 1, out_mute)) return 1;
    return 0;
}

static int ca_set_mute(AudioDeviceID dev, AudioObjectPropertyScope scope, UInt32 mute) {
    int ok = 0;
    if (ca_set_u32(dev, kAudioDevicePropertyMute, scope, 0, mute)) ok = 1;
    if (ca_set_u32(dev, kAudioDevicePropertyMute, scope, 1, mute)) ok = 1;
    if (ca_set_u32(dev, kAudioDevicePropertyMute, scope, 2, mute)) ok = 1;
    return ok;
}

static int device_has_data_source(AudioDeviceID dev, AudioObjectPropertyScope scope, UInt32 want_id) {
    UInt32 *ids = NULL, cnt = 0;
    if (!ca_get_source_ids(dev, scope, 0, &ids, &cnt)) return 0;
    int found = 0;
    for (UInt32 i = 0; i < cnt; i++) {
        if (ids[i] == want_id) { found = 1; break; }
    }
    free(ids);
    return found;
}

static AudioDeviceID find_output_device(void) {
    AudioDeviceID *devs = NULL;
    UInt32 cnt = 0;
    AudioDeviceID best = kAudioDeviceUnknown;
    AudioDeviceID spdf_fallback = kAudioDeviceUnknown;
    if (ca_get_all_devices(&devs, &cnt) == noErr && devs) {
        for (UInt32 i = 0; i < cnt; i++) {
            int out_ch = ca_get_channel_count(devs[i], kAudioDevicePropertyScopeOutput);
            if (out_ch <= 0) continue;
            char name[256];
            ca_get_device_name(devs[i], name, sizeof(name));
            int has_spdf = device_has_data_source(devs[i], kAudioDevicePropertyScopeOutput, FCC_SPDF);
            if (has_spdf && str_contains_ci(name, "Built-in Audio")) {
                best = devs[i];
                break;
            }
            if (has_spdf && spdf_fallback == kAudioDeviceUnknown) {
                spdf_fallback = devs[i];
            }
        }
        free(devs);
    }
    if (best != kAudioDeviceUnknown) return best;
    if (spdf_fallback != kAudioDeviceUnknown) return spdf_fallback;
    ca_get_default_device(0, &best);
    return best;
}

static AudioDeviceID find_spdif_input_device(void) {
    AudioDeviceID *devs = NULL;
    UInt32 cnt = 0;
    AudioDeviceID by_spdf = kAudioDeviceUnknown;
    AudioDeviceID by_name = kAudioDeviceUnknown;
    AudioDeviceID fallback = kAudioDeviceUnknown;
    if (ca_get_all_devices(&devs, &cnt) == noErr && devs) {
        for (UInt32 i = 0; i < cnt; i++) {
            int in_ch = ca_get_channel_count(devs[i], kAudioDevicePropertyScopeInput);
            if (in_ch <= 0) continue;
            if (device_has_data_source(devs[i], kAudioDevicePropertyScopeInput, FCC_SPDF)) {
                by_spdf = devs[i];
                break;
            }
            char name[256];
            ca_get_device_name(devs[i], name, sizeof(name));
            if (by_name == kAudioDeviceUnknown &&
                (str_contains_ci(name, "CS84") || str_contains_ci(name, "Topaz") ||
                 str_contains_ci(name, "Crystal") || str_contains_ci(name, "S/PDIF") ||
                 str_contains_ci(name, "Digital Input") || str_contains_ci(name, "DeviceName3"))) {
                by_name = devs[i];
            }
            if (fallback == kAudioDeviceUnknown) {
                fallback = devs[i];
            }
        }
        free(devs);
    }
    if (by_spdf != kAudioDeviceUnknown) return by_spdf;
    if (by_name != kAudioDeviceUnknown) return by_name;
    AudioDeviceID def_in = kAudioDeviceUnknown;
    ca_get_default_device(1, &def_in);
    return (def_in != kAudioDeviceUnknown) ? def_in : fallback;
}

static int select_input_clock_source(AudioDeviceID in_dev, int prefer_external,
                                     char *out_name, size_t out_cap, UInt32 *out_id) {
    out_name[0] = '\0';
    *out_id = 0;
    AudioObjectPropertyScope scopes[2] = {
        kAudioObjectPropertyScopeGlobal,
        kAudioDevicePropertyScopeInput
    };
    for (int s = 0; s < 2; s++) {
        AudioObjectPropertyScope sc = scopes[s];
        UInt32 *ids = NULL, cnt = 0;
        if (!ca_get_source_ids(in_dev, sc, 1, &ids, &cnt) || cnt == 0) continue;
        UInt32 ext_id = 0, int_id = 0;
        int has_ext = 0, has_int = 0;
        for (UInt32 i = 0; i < cnt; i++) {
            char nm[128];
            ca_get_source_name(in_dev, sc, 1, ids[i], nm, sizeof(nm));
            if (str_contains_ci(nm, "External") || str_contains_ci(nm, "Ext") || ids[i] == FCC_EXT) {
                ext_id = ids[i];
                has_ext = 1;
            } else if (str_contains_ci(nm, "Internal") || str_contains_ci(nm, "Int") || ids[i] == FCC_INT) {
                int_id = ids[i];
                has_int = 1;
            }
        }
        if (prefer_external && has_ext) {
            if (ca_set_u32(in_dev, kAudioDevicePropertyClockSource, sc, kAudioObjectPropertyElementMaster, ext_id)) {
                UInt32 actual = 0;
                if (ca_get_u32(in_dev, kAudioDevicePropertyClockSource, sc, kAudioObjectPropertyElementMaster, &actual) &&
                    actual == ext_id) {
                    *out_id = actual;
                    ca_get_source_name(in_dev, sc, 1, actual, out_name, out_cap);
                    free(ids);
                    return 1;
                }
            }
        }
        if (has_int) {
            ca_set_u32(in_dev, kAudioDevicePropertyClockSource, sc, kAudioObjectPropertyElementMaster, int_id);
        }
        UInt32 actual = 0;
        if (ca_get_u32(in_dev, kAudioDevicePropertyClockSource, sc, kAudioObjectPropertyElementMaster, &actual)) {
            *out_id = actual;
            ca_get_source_name(in_dev, sc, 1, actual, out_name, out_cap);
            free(ids);
            return 1;
        }
        free(ids);
    }
    return 0;
}

/* Generic sample conversion helpers for float32, int32/24-in-32, packed int24, int16 */

static inline uint32_t read_u32_be(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}
static inline uint32_t read_u32_le(const uint8_t *p) {
    return ((uint32_t)p[3] << 24) | ((uint32_t)p[2] << 16) | ((uint32_t)p[1] << 8) | (uint32_t)p[0];
}
static inline void write_u32_be(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)((v >> 24) & 0xFF);
    p[1] = (uint8_t)((v >> 16) & 0xFF);
    p[2] = (uint8_t)((v >> 8) & 0xFF);
    p[3] = (uint8_t)(v & 0xFF);
}
static inline void write_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)((v >> 8) & 0xFF);
    p[2] = (uint8_t)((v >> 16) & 0xFF);
    p[3] = (uint8_t)((v >> 24) & 0xFF);
}

static float read_sample_as_float(const AudioBufferList *abl, UInt32 frame, UInt32 ch,
                                  const AudioStreamBasicDescription *asbd) {
    if (!abl || abl->mNumberBuffers == 0) return 0.0f;
    const AudioBuffer *buf = NULL;
    UInt32 ch_in_buf = ch;
    UInt32 n_ch = asbd->mChannelsPerFrame > 0 ? asbd->mChannelsPerFrame : 2;
    int non_interleaved = (asbd->mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0 ||
                          (abl->mNumberBuffers > 1 && abl->mBuffers[0].mNumberChannels == 1);
    if (non_interleaved) {
        if (ch >= abl->mNumberBuffers) return 0.0f;
        buf = &abl->mBuffers[ch];
        ch_in_buf = 0;
        n_ch = 1;
    } else {
        buf = &abl->mBuffers[0];
        if (ch >= buf->mNumberChannels && buf->mNumberChannels > 0) ch_in_buf = ch % buf->mNumberChannels;
        if (buf->mNumberChannels > 0) n_ch = buf->mNumberChannels;
    }
    if (!buf->mData) return 0.0f;

    UInt32 bpf = asbd->mBytesPerFrame;
    if (bpf == 0) {
        UInt32 bpc = (asbd->mBitsPerChannel + 7) / 8;
        if (bpc == 0) bpc = 4;
        bpf = bpc * n_ch;
    }
    UInt32 bps = n_ch > 0 ? (bpf / n_ch) : 4;
    size_t off = (size_t)frame * bpf + (size_t)ch_in_buf * bps;
    if (off + bps > buf->mDataByteSize) return 0.0f;

    const uint8_t *p = (const uint8_t *)buf->mData + off;
    int is_float = (asbd->mFormatFlags & kAudioFormatFlagIsFloat) != 0;
    int is_be = (asbd->mFormatFlags & kAudioFormatFlagIsBigEndian) != 0;
    int is_signed = (asbd->mFormatFlags & kAudioFormatFlagIsSignedInteger) != 0;

    if (is_float && bps == 4) {
        uint32_t u = is_be ? read_u32_be(p) : read_u32_le(p);
        float f = 0.0f;
        memcpy(&f, &u, sizeof(f));
        return isfinite(f) ? f : 0.0f;
    }
    if (is_float && bps == 8) {
        uint64_t u = 0;
        if (is_be) {
            for (int i = 0; i < 8; i++) u = (u << 8) | p[i];
        } else {
            for (int i = 7; i >= 0; i--) u = (u << 8) | p[i];
        }
        double d = 0.0;
        memcpy(&d, &u, sizeof(d));
        return isfinite(d) ? (float)d : 0.0f;
    }
    if (is_signed && bps == 4) {
        int32_t s = (int32_t)(is_be ? read_u32_be(p) : read_u32_le(p));
        if (asbd->mBitsPerChannel == 24 && !(asbd->mFormatFlags & kAudioFormatFlagIsAlignedHigh)) {
            /* Sign-extend 24-bit value packed in lower 24 bits */
            if (s & 0x00800000) s |= (int32_t)0xFF000000;
            return (float)s / 8388608.0f;
        }
        return (float)s / 2147483648.0f;
    }
    if (is_signed && bps == 3) {
        int32_t s = is_be
            ? (((int32_t)p[0] << 16) | ((int32_t)p[1] << 8) | (int32_t)p[2])
            : (((int32_t)p[2] << 16) | ((int32_t)p[1] << 8) | (int32_t)p[0]);
        if (s & 0x00800000) s |= (int32_t)0xFF000000;
        return (float)s / 8388608.0f;
    }
    if (is_signed && bps == 2) {
        int16_t s = is_be
            ? (int16_t)(((uint16_t)p[0] << 8) | (uint16_t)p[1])
            : (int16_t)(((uint16_t)p[1] << 8) | (uint16_t)p[0]);
        return (float)s / 32768.0f;
    }
    return 0.0f;
}

static void write_sample_from_float(AudioBufferList *abl, UInt32 frame, UInt32 ch,
                                    float val, const AudioStreamBasicDescription *asbd) {
    if (!abl || abl->mNumberBuffers == 0) return;
    if (val > 1.0f) val = 1.0f;
    if (val < -1.0f) val = -1.0f;
    AudioBuffer *buf = NULL;
    UInt32 ch_in_buf = ch;
    UInt32 n_ch = asbd->mChannelsPerFrame > 0 ? asbd->mChannelsPerFrame : 2;
    int non_interleaved = (asbd->mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0 ||
                          (abl->mNumberBuffers > 1 && abl->mBuffers[0].mNumberChannels == 1);
    if (non_interleaved) {
        if (ch >= abl->mNumberBuffers) return;
        buf = &abl->mBuffers[ch];
        ch_in_buf = 0;
        n_ch = 1;
    } else {
        buf = &abl->mBuffers[0];
        if (ch >= buf->mNumberChannels && buf->mNumberChannels > 0) return;
        if (buf->mNumberChannels > 0) n_ch = buf->mNumberChannels;
    }
    if (!buf->mData) return;

    UInt32 bpf = asbd->mBytesPerFrame;
    if (bpf == 0) {
        UInt32 bpc = (asbd->mBitsPerChannel + 7) / 8;
        if (bpc == 0) bpc = 4;
        bpf = bpc * n_ch;
    }
    UInt32 bps = n_ch > 0 ? (bpf / n_ch) : 4;
    size_t off = (size_t)frame * bpf + (size_t)ch_in_buf * bps;
    if (off + bps > buf->mDataByteSize) return;

    uint8_t *p = (uint8_t *)buf->mData + off;
    int is_float = (asbd->mFormatFlags & kAudioFormatFlagIsFloat) != 0;
    int is_be = (asbd->mFormatFlags & kAudioFormatFlagIsBigEndian) != 0;
    int is_signed = (asbd->mFormatFlags & kAudioFormatFlagIsSignedInteger) != 0;

    if (is_float && bps == 4) {
        uint32_t u = 0;
        memcpy(&u, &val, sizeof(u));
        if (is_be) write_u32_be(p, u);
        else write_u32_le(p, u);
        return;
    }
    if (is_signed && bps == 4) {
        int32_t s = 0;
        if (asbd->mBitsPerChannel == 24 && !(asbd->mFormatFlags & kAudioFormatFlagIsAlignedHigh)) {
            double scaled = (double)val * 8388607.0;
            if (scaled > 8388607.0) scaled = 8388607.0;
            if (scaled < -8388608.0) scaled = -8388608.0;
            s = (int32_t)scaled;
        } else {
            double scaled = (double)val * 2147483647.0;
            if (scaled > 2147483647.0) scaled = 2147483647.0;
            if (scaled < -2147483648.0) scaled = -2147483648.0;
            s = (int32_t)scaled;
        }
        if (is_be) write_u32_be(p, (uint32_t)s);
        else write_u32_le(p, (uint32_t)s);
        return;
    }
    if (is_signed && bps == 3) {
        int32_t s = (int32_t)(val * 8388607.0f);
        if (is_be) {
            p[0] = (uint8_t)((s >> 16) & 0xFF);
            p[1] = (uint8_t)((s >> 8) & 0xFF);
            p[2] = (uint8_t)(s & 0xFF);
        } else {
            p[0] = (uint8_t)(s & 0xFF);
            p[1] = (uint8_t)((s >> 8) & 0xFF);
            p[2] = (uint8_t)((s >> 16) & 0xFF);
        }
        return;
    }
    if (is_signed && bps == 2) {
        int16_t s = (int16_t)(val * 32767.0f);
        if (is_be) {
            p[0] = (uint8_t)((s >> 8) & 0xFF);
            p[1] = (uint8_t)(s & 0xFF);
        } else {
            p[0] = (uint8_t)(s & 0xFF);
            p[1] = (uint8_t)((s >> 8) & 0xFF);
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Mode 1: --probe                                                           */
/* ------------------------------------------------------------------------- */

static void print_sources_json(FILE *fp, AudioDeviceID dev, int is_clock) {
    AudioObjectPropertyScope scopes[3] = {
        kAudioObjectPropertyScopeGlobal,
        kAudioDevicePropertyScopeOutput,
        kAudioDevicePropertyScopeInput
    };
    const char *snames[3] = {"glob", "out", "in"};
    int n_scopes = is_clock ? 3 : 2;
    int start_s = is_clock ? 0 : 1;
    int first = 1;
    fputc('[', fp);
    for (int s = start_s; s < start_s + n_scopes && s < 3; s++) {
        AudioObjectPropertyScope sc = scopes[s];
        UInt32 *ids = NULL, cnt = 0;
        if (!ca_get_source_ids(dev, sc, is_clock, &ids, &cnt)) continue;
        UInt32 active = 0;
        int has_active = ca_get_u32(
            dev,
            is_clock ? kAudioDevicePropertyClockSource : kAudioDevicePropertyDataSource,
            sc,
            kAudioObjectPropertyElementMaster,
            &active
        );
        for (UInt32 i = 0; i < cnt; i++) {
            char fcc[5], nm[256];
            fourcc_to_str(ids[i], fcc);
            ca_get_source_name(dev, sc, is_clock, ids[i], nm, sizeof(nm));
            if (!first) fputc(',', fp);
            first = 0;
            fprintf(fp, "{\"id\":%u,\"fourcc\":\"%s\",\"name\":", (unsigned)ids[i], fcc);
            json_print_escaped(fp, nm);
            fprintf(fp, ",\"scope\":\"%s\",\"active\":%s}",
                    snames[s], (has_active && ids[i] == active) ? "true" : "false");
        }
        free(ids);
    }
    fputc(']', fp);
}

static void print_available_rates_json(FILE *fp, AudioDeviceID dev) {
    AudioObjectPropertyAddress addr = {
        kAudioDevicePropertyAvailableNominalSampleRates,
        kAudioObjectPropertyScopeGlobal,
        kAudioObjectPropertyElementMaster
    };
    fputc('[', fp);
    UInt32 sz = 0;
    if (AudioObjectHasProperty(dev, &addr) &&
        AudioObjectGetPropertyDataSize(dev, &addr, 0, NULL, &sz) == noErr &&
        sz >= sizeof(AudioValueRange)) {
        UInt32 n = sz / sizeof(AudioValueRange);
        AudioValueRange *vr = (AudioValueRange *)malloc(sz);
        if (vr) {
            if (AudioObjectGetPropertyData(dev, &addr, 0, NULL, &sz, vr) == noErr) {
                for (UInt32 i = 0; i < n; i++) {
                    if (i > 0) fputc(',', fp);
                    if (fabs(vr[i].mMaximum - vr[i].mMinimum) < 0.5) {
                        fprintf(fp, "%.0f", sanitize_finite(vr[i].mMinimum));
                    } else {
                        fprintf(fp, "{\"min\":%.0f,\"max\":%.0f}",
                                sanitize_finite(vr[i].mMinimum),
                                sanitize_finite(vr[i].mMaximum));
                    }
                }
            }
            free(vr);
        }
    }
    fputc(']', fp);
}

static int mode_probe(void) {
    AudioDeviceID def_out = kAudioDeviceUnknown, def_in = kAudioDeviceUnknown;
    ca_get_default_device(0, &def_out);
    ca_get_default_device(1, &def_in);

    AudioDeviceID *devs = NULL;
    UInt32 cnt = 0;
    OSStatus err = ca_get_all_devices(&devs, &cnt);
    if (err != noErr) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"probe\",\"error\":\"AudioObjectGetPropertyData(devices) failed: %d\"}\n", (int)err);
        return 1;
    }

    FILE *fp = stdout;
    fprintf(fp, "{\"ok\":true,\"version\":\"%s\",\"mode\":\"probe\","
                "\"default_output_id\":%u,\"default_input_id\":%u,\"devices\":[",
            OFC_OPTICAL_VERSION, (unsigned)def_out, (unsigned)def_in);

    for (UInt32 i = 0; i < cnt; i++) {
        AudioDeviceID d = devs[i];
        char name[256];
        ca_get_device_name(d, name, sizeof(name));
        int in_ch = ca_get_channel_count(d, kAudioDevicePropertyScopeInput);
        int out_ch = ca_get_channel_count(d, kAudioDevicePropertyScopeOutput);
        const char *dir = (in_ch > 0 && out_ch > 0) ? "INOUT"
                        : (out_ch > 0) ? "OUT"
                        : (in_ch > 0) ? "IN" : "NONE";

        Float64 sr = 0.0, actual_sr = 0.0;
        int has_sr = ca_get_f64(d, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &sr);
        int has_asr = ca_get_f64(d, kAudioDevicePropertyActualSampleRate, kAudioObjectPropertyScopeGlobal, &actual_sr);

        UInt32 jack_out = 0, jack_in = 0;
        int has_jack_out = ca_get_u32(d, kAudioDevicePropertyJackIsConnected, kAudioDevicePropertyScopeOutput, 0, &jack_out);
        int has_jack_in = ca_get_u32(d, kAudioDevicePropertyJackIsConnected, kAudioDevicePropertyScopeInput, 0, &jack_in);

        UInt32 gone = 0;
        int has_gone = ca_get_u32(d, kAudioDevicePropertyDeviceIsRunningSomewhere, kAudioObjectPropertyScopeGlobal, 0, &gone);

        Float32 vol = 0.0f;
        int has_vol = 0;
        if (out_ch > 0) has_vol = ca_get_volume(d, kAudioDevicePropertyScopeOutput, &vol);
        if (!has_vol && in_ch > 0) has_vol = ca_get_volume(d, kAudioDevicePropertyScopeInput, &vol);

        UInt32 mute = 0;
        int has_mute = 0;
        if (out_ch > 0) has_mute = ca_get_mute(d, kAudioDevicePropertyScopeOutput, &mute);
        if (!has_mute && in_ch > 0) has_mute = ca_get_mute(d, kAudioDevicePropertyScopeInput, &mute);

        AudioStreamBasicDescription asbd_out, asbd_in;
        int has_asbd_out = (out_ch > 0) && ca_get_stream_asbd(d, kAudioDevicePropertyScopeOutput, &asbd_out);
        int has_asbd_in = (in_ch > 0) && ca_get_stream_asbd(d, kAudioDevicePropertyScopeInput, &asbd_in);

        if (i > 0) fputc(',', fp);
        fprintf(fp, "{\"id\":%u,\"name\":", (unsigned)d);
        json_print_escaped(fp, name);
        fprintf(fp, ",\"dir\":\"%s\",\"input_channels\":%d,\"output_channels\":%d", dir, in_ch, out_ch);
        fprintf(fp, ",\"is_default_output\":%s,\"is_default_input\":%s",
                d == def_out ? "true" : "false", d == def_in ? "true" : "false");
        fputs(",\"sample_rate\":", fp);
        if (has_sr) json_print_double(fp, sr, 1); else fputs("null", fp);
        fputs(",\"actual_sample_rate\":", fp);
        if (has_asr) json_print_double(fp, actual_sr, 1); else fputs("null", fp);
        fputs(",\"available_rates\":", fp);
        print_available_rates_json(fp, d);
        fputs(",\"data_sources\":", fp);
        print_sources_json(fp, d, 0);
        fputs(",\"clock_sources\":", fp);
        print_sources_json(fp, d, 1);
        fputs(",\"jack_connected\":", fp);
        if (has_jack_out || has_jack_in) {
            fprintf(fp, "%s", ((has_jack_out && jack_out) || (has_jack_in && jack_in)) ? "true" : "false");
        } else {
            fputs("null", fp);
        }
        fputs(",\"running_somewhere\":", fp);
        if (has_gone) fprintf(fp, "%s", gone ? "true" : "false"); else fputs("null", fp);
        fputs(",\"volume\":", fp);
        if (has_vol) json_print_double(fp, (double)vol, 4); else fputs("null", fp);
        fputs(",\"mute\":", fp);
        if (has_mute) fprintf(fp, "%s", mute ? "true" : "false"); else fputs("null", fp);
        fputs(",\"output_asbd\":", fp);
        if (has_asbd_out) json_print_asbd(fp, &asbd_out); else fputs("null", fp);
        fputs(",\"input_asbd\":", fp);
        if (has_asbd_in) json_print_asbd(fp, &asbd_in); else fputs("null", fp);
        fputc('}', fp);
    }

    fputs("]}\n", fp);
    free(devs);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Signal math helpers                                                       */
/* ------------------------------------------------------------------------- */

static double goertzel_mag(const float *x, size_t n, double freq_hz, double rate_hz) {
    if (n == 0 || rate_hz <= 0.0) return 0.0;
    double omega = 2.0 * M_PI * freq_hz / rate_hz;
    double coeff = 2.0 * cos(omega);
    double s_prev = 0.0, s_prev2 = 0.0;
    for (size_t i = 0; i < n; i++) {
        double s = (double)x[i] + coeff * s_prev - s_prev2;
        s_prev2 = s_prev;
        s_prev = s;
    }
    double re = s_prev - s_prev2 * cos(omega);
    double im = s_prev2 * sin(omega);
    return (2.0 / (double)n) * sqrt(re * re + im * im);
}

/* Build a 50ms Hann-windowed linear chirp (600 Hz -> 3600 Hz) */
static void build_chirp(float *buf, size_t len, double rate_hz) {
    double f0 = 600.0, f1 = 3600.0;
    double dur = (double)len / rate_hz;
    double k = (f1 - f0) / dur;
    for (size_t i = 0; i < len; i++) {
        double t = (double)i / rate_hz;
        double phase = 2.0 * M_PI * (f0 * t + 0.5 * k * t * t);
        double w = 0.5 * (1.0 - cos(2.0 * M_PI * (double)i / (double)(len > 1 ? len - 1 : 1)));
        buf[i] = (float)(0.65 * w * sin(phase));
    }
}

/* ------------------------------------------------------------------------- */
/* Mode 2: --loopback-test                                                   */
/* ------------------------------------------------------------------------- */

typedef struct {
    float *tx_l;
    float *tx_r;
    size_t total_frames;
    size_t pos;
    AudioStreamBasicDescription asbd;
    uint64_t first_host;
    uint64_t last_host;
    double first_sample_time;
    double last_sample_time;
    double expected_next_st;
    int has_first;
    UInt32 gaps;
    UInt32 callbacks;
    volatile int done;
} LoopTxState;

typedef struct {
    float *rx_l;
    float *rx_r;
    size_t total_frames;
    size_t pos;
    AudioStreamBasicDescription asbd;
    uint64_t first_host;
    uint64_t last_host;
    double first_sample_time;
    double last_sample_time;
    double expected_next_st;
    int has_first;
    UInt32 gaps;
    UInt32 callbacks;
    UInt32 zero_cb_during_active;
    int seen_signal;
    volatile int done;
} LoopRxState;

static OSStatus loopback_tx_ioproc(AudioDeviceID dev,
                                   const AudioTimeStamp *inNow,
                                   const AudioBufferList *inInputData,
                                   const AudioTimeStamp *inInputTime,
                                   AudioBufferList *outOutputData,
                                   const AudioTimeStamp *inOutputTime,
                                   void *ctx) {
    (void)dev; (void)inInputData; (void)inInputTime;
    LoopTxState *st = (LoopTxState *)ctx;
    UInt32 n_frames = 0;
    if (outOutputData && outOutputData->mNumberBuffers > 0) {
        UInt32 n_ch = (st->asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved)
                        ? 1 : (st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2);
        UInt32 bpf = st->asbd.mBytesPerFrame > 0 ? st->asbd.mBytesPerFrame : n_ch * 4;
        n_frames = outOutputData->mBuffers[0].mDataByteSize / bpf;
    }
    const AudioTimeStamp *ts = (inOutputTime && (inOutputTime->mFlags & kAudioTimeStampHostTimeValid))
                                 ? inOutputTime : inNow;
    uint64_t ht = (ts && (ts->mFlags & kAudioTimeStampHostTimeValid)) ? ts->mHostTime : now_host_ticks();
    double smt = (inOutputTime && (inOutputTime->mFlags & kAudioTimeStampSampleTimeValid))
                   ? inOutputTime->mSampleTime : (double)st->pos;

    if (!st->has_first) {
        st->has_first = 1;
        st->first_host = ht;
        st->first_sample_time = smt;
    } else if (inOutputTime && (inOutputTime->mFlags & kAudioTimeStampSampleTimeValid)) {
        if (fabs(smt - st->expected_next_st) > 1.5) st->gaps++;
    }
    st->last_host = ht;
    st->last_sample_time = smt;
    st->expected_next_st = smt + (double)n_frames;
    st->callbacks++;

    UInt32 out_ch = st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2;
    for (UInt32 i = 0; i < n_frames; i++) {
        float vl = 0.0f, vr = 0.0f;
        if (st->pos < st->total_frames) {
            vl = st->tx_l[st->pos];
            vr = st->tx_r[st->pos];
            st->pos++;
        } else {
            st->done = 1;
        }
        write_sample_from_float(outOutputData, i, 0, vl, &st->asbd);
        if (out_ch > 1) write_sample_from_float(outOutputData, i, 1, vr, &st->asbd);
        for (UInt32 c = 2; c < out_ch; c++) write_sample_from_float(outOutputData, i, c, 0.0f, &st->asbd);
    }
    return noErr;
}

static OSStatus loopback_rx_ioproc(AudioDeviceID dev,
                                   const AudioTimeStamp *inNow,
                                   const AudioBufferList *inInputData,
                                   const AudioTimeStamp *inInputTime,
                                   AudioBufferList *outOutputData,
                                   const AudioTimeStamp *inOutputTime,
                                   void *ctx) {
    (void)dev; (void)outOutputData; (void)inOutputTime;
    LoopRxState *st = (LoopRxState *)ctx;
    UInt32 n_frames = 0;
    if (inInputData && inInputData->mNumberBuffers > 0) {
        UInt32 n_ch = (st->asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved)
                        ? 1 : (st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2);
        UInt32 bpf = st->asbd.mBytesPerFrame > 0 ? st->asbd.mBytesPerFrame : n_ch * 4;
        n_frames = inInputData->mBuffers[0].mDataByteSize / bpf;
    }
    const AudioTimeStamp *ts = (inInputTime && (inInputTime->mFlags & kAudioTimeStampHostTimeValid))
                                 ? inInputTime : inNow;
    uint64_t ht = (ts && (ts->mFlags & kAudioTimeStampHostTimeValid)) ? ts->mHostTime : now_host_ticks();
    double smt = (inInputTime && (inInputTime->mFlags & kAudioTimeStampSampleTimeValid))
                   ? inInputTime->mSampleTime : (double)st->pos;

    if (!st->has_first) {
        st->has_first = 1;
        st->first_host = ht;
        st->first_sample_time = smt;
    } else if (inInputTime && (inInputTime->mFlags & kAudioTimeStampSampleTimeValid)) {
        if (fabs(smt - st->expected_next_st) > 1.5) st->gaps++;
    }
    st->last_host = ht;
    st->last_sample_time = smt;
    st->expected_next_st = smt + (double)n_frames;
    st->callbacks++;

    UInt32 in_ch = st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2;
    float max_cb = 0.0f;
    size_t start_pos = st->pos;
    for (UInt32 i = 0; i < n_frames; i++) {
        float vl = read_sample_as_float(inInputData, i, 0, &st->asbd);
        float vr = (in_ch > 1) ? read_sample_as_float(inInputData, i, 1, &st->asbd) : vl;
        if (fabsf(vl) > max_cb) max_cb = fabsf(vl);
        if (fabsf(vr) > max_cb) max_cb = fabsf(vr);
        if (st->pos < st->total_frames) {
            st->rx_l[st->pos] = vl;
            st->rx_r[st->pos] = vr;
            st->pos++;
        } else {
            st->done = 1;
        }
    }
    if (max_cb >= 0.005f) {
        st->seen_signal = 1;
    } else if (st->seen_signal && start_pos > 1000 && st->pos < st->total_frames) {
        st->zero_cb_during_active++;
    }
    return noErr;
}

static int mode_loopback_test(int seconds, double req_rate, int restore_route, int force_spdf_route, int force_rate) {
    if (seconds < 2) seconds = 2;
    if (seconds > 60) seconds = 60;
    if (req_rate != 44100.0 && req_rate != 48000.0) req_rate = 48000.0;

    AudioDeviceID out_dev = find_output_device();
    AudioDeviceID in_dev = find_spdif_input_device();
    if (out_dev == kAudioDeviceUnknown || in_dev == kAudioDeviceUnknown) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"loopback-test\",\"error\":\"audio device missing\",\"out_dev\":%u,\"in_dev\":%u}\n",
                (unsigned)out_dev, (unsigned)in_dev);
        return 1;
    }

    char out_name[256], in_name[256];
    ca_get_device_name(out_dev, out_name, sizeof(out_name));
    ca_get_device_name(in_dev, in_name, sizeof(in_name));

    /* Save current output & input state */
    UInt32 saved_out_src = 0;
    int has_saved_out_src = ca_get_u32(out_dev, kAudioDevicePropertyDataSource,
                                       kAudioDevicePropertyScopeOutput, 0, &saved_out_src);
    Float32 saved_vol = 0.65f;
    int has_saved_vol = ca_get_volume(out_dev, kAudioDevicePropertyScopeOutput, &saved_vol);
    UInt32 saved_mute = 0;
    int has_saved_mute = ca_get_mute(out_dev, kAudioDevicePropertyScopeOutput, &saved_mute);
    Float64 saved_out_rate = 0.0, saved_in_rate = 0.0;
    int has_saved_out_rate = ca_get_f64(out_dev, kAudioDevicePropertyNominalSampleRate,
                                        kAudioObjectPropertyScopeGlobal, &saved_out_rate);
    int has_saved_in_rate = ca_get_f64(in_dev, kAudioDevicePropertyNominalSampleRate,
                                       kAudioObjectPropertyScopeGlobal, &saved_in_rate);

    /* On PowerMac11,2 (AppleOnyxAudio / PCM3052), TOSLINK S/PDIF TX mirrors
     * the active output stream even on 'ispk'. Switching kAudioDevicePropertyDataSource
     * ('ssrc') on 10.8.5 PPC stalls coreaudiod's output IOThread until coreaudiod restarts,
     * so only switch to 'spdf' when explicitly requested via --force-spdf-route. */
    int switched_spdf = 0;
    if (force_spdf_route && (!has_saved_out_src || saved_out_src != FCC_SPDF)) {
        switched_spdf = ca_set_u32(out_dev, kAudioDevicePropertyDataSource,
                                   kAudioDevicePropertyScopeOutput, 0, FCC_SPDF);
    }
    int changed_out_rate = 0;
    ca_set_volume(out_dev, kAudioDevicePropertyScopeOutput, 1.0f);
    ca_set_mute(out_dev, kAudioDevicePropertyScopeOutput, 0);
    if (!has_saved_out_rate || fabs(saved_out_rate - req_rate) > 1.0) {
        if (force_rate) {
            changed_out_rate = ca_set_f64(out_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, req_rate);
        } else {
            fprintf(stderr, "[ofc_optical_loopback] WARN: output rate=%.1f != requested %.1f; skipping dynamic rate switch (pass --force-rate to override; switching can stall 10.8.5 coreaudiod)\n",
                    saved_out_rate, req_rate);
        }
    }
    int changed_in_rate = 0;
    if (!has_saved_in_rate || fabs(saved_in_rate - req_rate) > 1.0) {
        if (force_rate) {
            changed_in_rate = ca_set_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, req_rate);
        } else {
            fprintf(stderr, "[ofc_optical_loopback] WARN: input rate=%.1f != requested %.1f; skipping dynamic rate switch (pass --force-rate to override)\n",
                    saved_in_rate, req_rate);
        }
    }

    char clock_name[128];
    UInt32 clock_id = 0;
    if (!select_input_clock_source(in_dev, 1, clock_name, sizeof(clock_name), &clock_id)) {
        snprintf(clock_name, sizeof(clock_name), "InternalClock (device-default)");
    }

    /* Allow PLL & S/PDIF carrier lock settle (wait for rate change if requested) */
    for (int w = 0; w < 15 && (changed_out_rate || changed_in_rate); w++) {
        Float64 o_cur = 0.0, i_cur = 0.0;
        ca_get_f64(out_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &o_cur);
        ca_get_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &i_cur);
        if (fabs(o_cur - req_rate) < 1.0 && fabs(i_cur - req_rate) < 1.0) break;
        usleep(100000);
    }
    usleep(300000);

    AudioStreamBasicDescription tx_asbd, rx_asbd;
    ca_get_stream_asbd(out_dev, kAudioDevicePropertyScopeOutput, &tx_asbd);
    ca_get_stream_asbd(in_dev, kAudioDevicePropertyScopeInput, &rx_asbd);

    fprintf(stderr, "[ofc_optical_loopback] TX dev=%u (%s) rate=%.1f fmt=%u bits=%u flags=0x%x ch=%u bpf=%u\n",
            (unsigned)out_dev, out_name, tx_asbd.mSampleRate, (unsigned)tx_asbd.mFormatID,
            (unsigned)tx_asbd.mBitsPerChannel, (unsigned)tx_asbd.mFormatFlags,
            (unsigned)tx_asbd.mChannelsPerFrame, (unsigned)tx_asbd.mBytesPerFrame);
    fprintf(stderr, "[ofc_optical_loopback] RX dev=%u (%s) rate=%.1f fmt=%u bits=%u flags=0x%x ch=%u bpf=%u clock=%s\n",
            (unsigned)in_dev, in_name, rx_asbd.mSampleRate, (unsigned)rx_asbd.mFormatID,
            (unsigned)rx_asbd.mBitsPerChannel, (unsigned)rx_asbd.mFormatFlags,
            (unsigned)rx_asbd.mChannelsPerFrame, (unsigned)rx_asbd.mBytesPerFrame, clock_name);

    double rate = (tx_asbd.mSampleRate > 1000.0) ? tx_asbd.mSampleRate : req_rate;
    double rx_rate = (rx_asbd.mSampleRate > 1000.0) ? rx_asbd.mSampleRate : req_rate;
    size_t total_frames = (size_t)((double)seconds * rate);
    size_t rx_total_frames = (size_t)((double)(seconds + 1) * rx_rate);
    size_t preroll_frames = (size_t)(1.0 * rate);
    size_t chirp_frames = (size_t)(0.050 * rate);
    if (chirp_frames < 128) chirp_frames = 128;

    float *tx_l = (float *)calloc(total_frames, sizeof(float));
    float *tx_r = (float *)calloc(total_frames, sizeof(float));
    float *rx_l = (float *)calloc(rx_total_frames, sizeof(float));
    float *rx_r = (float *)calloc(rx_total_frames, sizeof(float));
    float *chirp = (float *)calloc(chirp_frames, sizeof(float));
    if (!tx_l || !tx_r || !rx_l || !rx_r || !chirp) {
        free(tx_l); free(tx_r); free(rx_l); free(rx_r); free(chirp);
        fprintf(stdout, "{\"ok\":false,\"mode\":\"loopback-test\",\"error\":\"oom\"}\n");
        return 1;
    }

    /* Pre-roll 1.0 s: 440 Hz Left / 1000 Hz Right */
    for (size_t i = 0; i < preroll_frames && i < total_frames; i++) {
        double t = (double)i / rate;
        tx_l[i] = (float)(0.5 * sin(2.0 * M_PI * 440.0 * t));
        tx_r[i] = (float)(0.5 * sin(2.0 * M_PI * 1000.0 * t));
    }
    /* Sync pulses: 50 ms chirp every 1.0 s starting at t=1.0s */
    build_chirp(chirp, chirp_frames, rate);
    size_t first_pulse_frame = preroll_frames;
    int pulse_count = 0;
    for (size_t p = first_pulse_frame; p + chirp_frames < total_frames; p += (size_t)rate) {
        for (size_t i = 0; i < chirp_frames; i++) {
            tx_l[p + i] = chirp[i];
            tx_r[p + i] = chirp[i];
        }
        pulse_count++;
    }

    LoopTxState tx_st;
    memset(&tx_st, 0, sizeof(tx_st));
    tx_st.tx_l = tx_l;
    tx_st.tx_r = tx_r;
    tx_st.total_frames = total_frames;
    tx_st.asbd = tx_asbd;

    LoopRxState rx_st;
    memset(&rx_st, 0, sizeof(rx_st));
    rx_st.rx_l = rx_l;
    rx_st.rx_r = rx_r;
    rx_st.total_frames = rx_total_frames;
    rx_st.asbd = rx_asbd;

    AudioDeviceIOProcID tx_id = NULL, rx_id = NULL;
    OSStatus e_rx_c = AudioDeviceCreateIOProcID(in_dev, loopback_rx_ioproc, &rx_st, &rx_id);
    OSStatus e_tx_c = AudioDeviceCreateIOProcID(out_dev, loopback_tx_ioproc, &tx_st, &tx_id);
    if (e_rx_c != noErr || e_tx_c != noErr) {
        if (rx_id) AudioDeviceDestroyIOProcID(in_dev, rx_id);
        if (tx_id) AudioDeviceDestroyIOProcID(out_dev, tx_id);
        free(tx_l); free(tx_r); free(rx_l); free(rx_r); free(chirp);
        fprintf(stdout, "{\"ok\":false,\"mode\":\"loopback-test\",\"error\":\"AudioDeviceCreateIOProcID failed\",\"rx_err\":%d,\"tx_err\":%d}\n",
                (int)e_rx_c, (int)e_tx_c);
        return 1;
    }

    OSStatus e_rx_s = AudioDeviceStart(in_dev, rx_id);
    OSStatus e_tx_s = AudioDeviceStart(out_dev, tx_id);

    int max_wait_ms = (seconds + 2) * 1000;
    int waited = 0;
    while (!g_stop && (!tx_st.done || rx_st.pos < (size_t)((double)seconds * rx_rate + 0.35 * rx_rate)) && waited < max_wait_ms) {
        usleep(20000);
        waited += 20;
    }

    AudioDeviceStop(out_dev, tx_id);
    AudioDeviceStop(in_dev, rx_id);
    AudioDeviceDestroyIOProcID(out_dev, tx_id);
    AudioDeviceDestroyIOProcID(in_dev, rx_id);

    /* Optionally restore original output route/volume/mute/rate */
    if (restore_route) {
        if (switched_spdf && has_saved_out_src) {
            ca_set_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, saved_out_src);
        }
        if (has_saved_vol) ca_set_volume(out_dev, kAudioDevicePropertyScopeOutput, saved_vol);
        if (has_saved_mute) ca_set_mute(out_dev, kAudioDevicePropertyScopeOutput, saved_mute);
        if (changed_out_rate && has_saved_out_rate && saved_out_rate > 1000.0) {
            ca_set_f64(out_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, saved_out_rate);
        }
        if (changed_in_rate && has_saved_in_rate && saved_in_rate > 1000.0) {
            ca_set_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, saved_in_rate);
        }
    }

    /* Analyze captured RX buffer */
    size_t n_rx = rx_st.pos;
    double sum_l = 0.0, sum_r = 0.0;
    for (size_t i = 0; i < n_rx; i++) {
        sum_l += rx_l[i];
        sum_r += rx_r[i];
    }
    double dc_l = n_rx > 0 ? sum_l / (double)n_rx : 0.0;
    double dc_r = n_rx > 0 ? sum_r / (double)n_rx : 0.0;

    double sq_l = 0.0, sq_r = 0.0;
    double peak_l = 0.0, peak_r = 0.0;
    for (size_t i = 0; i < n_rx; i++) {
        double vl = rx_l[i] - dc_l;
        double vr = rx_r[i] - dc_r;
        sq_l += vl * vl;
        sq_r += vr * vr;
        if (fabs(vl) > peak_l) peak_l = fabs(vl);
        if (fabs(vr) > peak_r) peak_r = fabs(vr);
    }
    double rms_l = n_rx > 0 ? sqrt(sq_l / (double)n_rx) : 0.0;
    double rms_r = n_rx > 0 ? sqrt(sq_r / (double)n_rx) : 0.0;

    /* Host-time offset between RX start and TX start:
     * If TX frame 0 played at tx_first_ms and RX frame 0 captured at rx_first_ms,
     * a pulse at TX frame p should appear in RX near:
     *   rx_expected_frame = ((tx_first_ms + p/rate*1000) - rx_first_ms) * rx_rate / 1000.
     */
    double tx_first_ms = host_to_ms(tx_st.first_host);
    double rx_first_ms = host_to_ms(rx_st.first_host);

    /* Cross-correlate against chirp around the first pulse (and average over all pulses!) */
    double corr_energy_sum = 0.0;
    double best_corr = 0.0;
    long best_lag = 0;
    double sum_abs_corr = 0.0;
    size_t n_lags_eval = 0;

    double chirp_e = 0.0;
    for (size_t i = 0; i < chirp_frames; i++) chirp_e += (double)chirp[i] * (double)chirp[i];
    double chirp_norm = sqrt(chirp_e > 0.0 ? chirp_e : 1.0);

    long search_lo = -(long)(0.2 * rx_rate);
    long search_hi = (long)(0.6 * rx_rate);
    if (n_rx > chirp_frames && pulse_count > 0) {
        /* Coarse step 4 samples first for speed on PPC32, then fine +-16 samples */
        double best_coarse = -1.0;
        long best_coarse_lag = 0;
        for (long lag = search_lo; lag <= search_hi; lag += 4) {
            double acc = 0.0;
            double e_sig = 0.0;
            int valid = 0;
            for (int k = 0; k < pulse_count; k++) {
                double p_ms = tx_first_ms + ((double)(first_pulse_frame + (size_t)k * (size_t)rate) / rate) * 1000.0;
                long idx = (long)llround((p_ms - rx_first_ms) * rx_rate / 1000.0) + lag;
                if (idx < 0 || (size_t)idx + chirp_frames >= n_rx) continue;
                valid++;
                for (size_t j = 0; j < chirp_frames; j += 2) {
                    double s = 0.5 * ((rx_l[idx + j] - dc_l) + (rx_r[idx + j] - dc_r));
                    acc += s * (double)chirp[j];
                    e_sig += s * s;
                }
            }
            if (valid == 0) continue;
            double c = fabs(acc) / (sqrt(e_sig + 1e-12) * (chirp_norm / sqrt(2.0)) * sqrt((double)valid));
            sum_abs_corr += c * c;
            n_lags_eval++;
            if (c > best_coarse) {
                best_coarse = c;
                best_coarse_lag = lag;
            }
        }
        for (long lag = best_coarse_lag - 16; lag <= best_coarse_lag + 16; lag++) {
            double acc = 0.0;
            double e_sig = 0.0;
            int valid = 0;
            for (int k = 0; k < pulse_count; k++) {
                double p_ms = tx_first_ms + ((double)(first_pulse_frame + (size_t)k * (size_t)rate) / rate) * 1000.0;
                long idx = (long)llround((p_ms - rx_first_ms) * rx_rate / 1000.0) + lag;
                if (idx < 0 || (size_t)idx + chirp_frames >= n_rx) continue;
                valid++;
                for (size_t j = 0; j < chirp_frames; j++) {
                    double s = 0.5 * ((rx_l[idx + j] - dc_l) + (rx_r[idx + j] - dc_r));
                    acc += s * (double)chirp[j];
                    e_sig += s * s;
                }
            }
            if (valid == 0) continue;
            double c = fabs(acc) / (sqrt(e_sig + 1e-12) * chirp_norm * sqrt((double)valid));
            if (c > best_corr) {
                best_corr = c;
                best_lag = lag;
            }
        }
        corr_energy_sum = (n_lags_eval > 0) ? sqrt(sum_abs_corr / (double)n_lags_eval) : 1e-6;
    }

    double corr_snr_db = 0.0;
    if (best_corr > 1e-9 && corr_energy_sum > 1e-9) {
        corr_snr_db = 20.0 * log10(best_corr / corr_energy_sum);
    }

    /* L/R separation & channel swap on pre-roll 440Hz(L)/1000Hz(R) aligned by best_lag */
    double pre_ms_start = tx_first_ms + 250.0;
    long pre_rx_start = (long)llround((pre_ms_start - rx_first_ms) * rx_rate / 1000.0) + best_lag;
    size_t pre_len = (size_t)(0.55 * rx_rate);
    if (pre_rx_start < 0) pre_rx_start = 0;
    if ((size_t)pre_rx_start + pre_len > n_rx) {
        pre_len = (n_rx > (size_t)pre_rx_start) ? (n_rx - (size_t)pre_rx_start) : 0;
    }
    double l_440 = 0.0, l_1000 = 0.0, r_440 = 0.0, r_1000 = 0.0;
    if (pre_len >= 256) {
        l_440 = goertzel_mag(rx_l + pre_rx_start, pre_len, 440.0, rx_rate);
        l_1000 = goertzel_mag(rx_l + pre_rx_start, pre_len, 1000.0, rx_rate);
        r_440 = goertzel_mag(rx_r + pre_rx_start, pre_len, 440.0, rx_rate);
        r_1000 = goertzel_mag(rx_r + pre_rx_start, pre_len, 1000.0, rx_rate);
    }
    double sep_l = 20.0 * log10((l_440 + 1e-9) / (l_1000 + 1e-9));
    double sep_r = 20.0 * log10((r_1000 + 1e-9) / (r_440 + 1e-9));
    double lr_separation_db = 0.5 * (sep_l + sep_r);
    int lr_swap_detected = (l_1000 > l_440 * 2.0 && r_440 > r_1000 * 2.0);

    double roundtrip_latency_ms = (double)best_lag * 1000.0 / rx_rate;

    /* Sample slip estimate comparing host time elapsed vs sampleTime elapsed */
    double tx_dt_s = (host_to_ms(tx_st.last_host) - host_to_ms(tx_st.first_host)) / 1000.0;
    double rx_dt_s = (host_to_ms(rx_st.last_host) - host_to_ms(rx_st.first_host)) / 1000.0;
    double tx_rate_meas = (tx_dt_s > 0.1) ? ((tx_st.last_sample_time - tx_st.first_sample_time) / tx_dt_s) : rate;
    double rx_rate_meas = (rx_dt_s > 0.1) ? ((rx_st.last_sample_time - rx_st.first_sample_time) / rx_dt_s) : rx_rate;
    double sample_slips = (tx_dt_s > 0.1 && rx_dt_s > 0.1)
                            ? fabs(rx_rate_meas - tx_rate_meas) * fmin(tx_dt_s, rx_dt_s) : 0.0;

    int loopback_detected = (corr_snr_db >= 15.0 && fmax(rms_l, rms_r) >= 0.01);

    FILE *fp = stdout;
    fprintf(fp, "{\"ok\":true,\"version\":\"%s\",\"mode\":\"loopback-test\",", OFC_OPTICAL_VERSION);
    fprintf(fp, "\"loopback_detected\":%s,", loopback_detected ? "true" : "false");
    fprintf(fp, "\"rate\":%.0f,\"requested_rate\":%.0f,", rx_rate, req_rate);
    fputs("\"output_device\":", fp); json_print_escaped(fp, out_name);
    fputs(",\"input_device\":", fp); json_print_escaped(fp, in_name);
    fprintf(fp, ",\"switched_to_spdf\":%s,\"restored_route\":%s,",
            switched_spdf ? "true" : "false", restore_route ? "true" : "false");
    fputs("\"clock_source\":", fp); json_print_escaped(fp, clock_name);
    fprintf(fp, ",\"rx_rms_l\":%.6f,\"rx_rms_r\":%.6f,\"rx_peak_l\":%.6f,\"rx_peak_r\":%.6f,",
            sanitize_finite(rms_l), sanitize_finite(rms_r), sanitize_finite(peak_l), sanitize_finite(peak_r));
    fprintf(fp, "\"lr_separation_db\":%.2f,\"lr_swap_detected\":%s,",
            sanitize_finite(lr_separation_db), lr_swap_detected ? "true" : "false");
    fprintf(fp, "\"corr_snr_db\":%.2f,\"corr_peak\":%.4f,",
            sanitize_finite(corr_snr_db), sanitize_finite(best_corr));
    fprintf(fp, "\"roundtrip_samples\":%ld,\"roundtrip_latency_ms\":%.3f,",
            best_lag, sanitize_finite(roundtrip_latency_ms));
    fprintf(fp, "\"dropouts\":%u,\"sample_slips\":%.2f,",
            (unsigned)(rx_st.gaps + tx_st.gaps),
            sanitize_finite(sample_slips));
    fprintf(fp, "\"dc_offset_l\":%.6f,\"dc_offset_r\":%.6f,",
            sanitize_finite(dc_l), sanitize_finite(dc_r));
    fprintf(fp, "\"mSampleTime_gaps\":%u,\"tx_gaps\":%u,\"rx_gaps\":%u,",
            (unsigned)(rx_st.gaps + tx_st.gaps), (unsigned)tx_st.gaps, (unsigned)rx_st.gaps);
    fprintf(fp, "\"tx_start_err\":%d,\"rx_start_err\":%d,\"tx_callbacks\":%u,\"rx_callbacks\":%u,\"tx_frames_sent\":%lu,\"rx_frames_captured\":%lu,",
            (int)e_tx_s, (int)e_rx_s, (unsigned)tx_st.callbacks, (unsigned)rx_st.callbacks,
            (unsigned long)tx_st.pos, (unsigned long)rx_st.pos);
    fprintf(fp, "\"zero_cb_during_active\":%u,", (unsigned)rx_st.zero_cb_during_active);
    fprintf(fp, "\"tx_rate_actual\":%.2f,\"rx_rate_actual\":%.2f,",
            sanitize_finite(tx_rate_meas), sanitize_finite(rx_rate_meas));
    fputs("\"tx_asbd\":", fp); json_print_asbd(fp, &tx_asbd);
    fputs(",\"rx_asbd\":", fp); json_print_asbd(fp, &rx_asbd);
    fputs("}\n", fp);

    free(tx_l); free(tx_r); free(rx_l); free(rx_r); free(chirp);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Display capture helper (CGDisplayCreateImageForRect via dlsym + fallback) */
/* ------------------------------------------------------------------------- */

typedef CGImageRef (*CGDisplayCreateImageForRect_fn)(CGDirectDisplayID, CGRect);

static CGImageRef capture_screen_rect(CGRect rect, const char **out_api) {
    static int resolved = 0;
    static CGDisplayCreateImageForRect_fn p_create_rect = NULL;
    if (!resolved) {
        resolved = 1;
        p_create_rect = (CGDisplayCreateImageForRect_fn)dlsym(RTLD_DEFAULT, "CGDisplayCreateImageForRect");
    }
    if (p_create_rect) {
        CGImageRef img = p_create_rect(CGMainDisplayID(), rect);
        if (img) {
            if (out_api) *out_api = "CGDisplayCreateImageForRect";
            return img;
        }
    }
    CGImageRef img = CGWindowListCreateImage(
        rect,
        kCGWindowListOptionOnScreenOnly,
        kCGNullWindowID,
        kCGWindowImageDefault
    );
    if (img && out_api) *out_api = "CGWindowListCreateImage";
    return img;
}

static int compute_image_luma_grid(CGImageRef img, int gw, int gh,
                                   uint8_t *out_grid, double *out_mean) {
    if (!img || gw <= 0 || gh <= 0) return 0;
    size_t row_bytes = (size_t)gw * 4;
    uint8_t *px = (uint8_t *)calloc((size_t)gh, row_bytes);
    if (!px) return 0;
    CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx = CGBitmapContextCreate(
        px, (size_t)gw, (size_t)gh, 8, row_bytes, cs,
        kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Big
    );
    CGColorSpaceRelease(cs);
    if (!ctx) {
        free(px);
        return 0;
    }
    CGContextSetInterpolationQuality(ctx, kCGInterpolationLow);
    CGContextDrawImage(ctx, CGRectMake(0, 0, (CGFloat)gw, (CGFloat)gh), img);
    CGContextRelease(ctx);

    double sum = 0.0;
    size_t n = (size_t)gw * (size_t)gh;
    for (int y = 0; y < gh; y++) {
        const uint8_t *row = px + (size_t)y * row_bytes;
        for (int x = 0; x < gw; x++) {
            /* Big-endian premultiplied ARGB */
            double r = (double)row[x * 4 + 1];
            double g = (double)row[x * 4 + 2];
            double b = (double)row[x * 4 + 3];
            double l = 0.299 * r + 0.587 * g + 0.114 * b;
            if (l < 0.0) l = 0.0;
            if (l > 255.0) l = 255.0;
            if (out_grid) out_grid[y * gw + x] = (uint8_t)l;
            sum += l;
        }
    }
    free(px);
    if (out_mean) *out_mean = (n > 0) ? (sum / (double)n) : 0.0;
    return 1;
}

static int save_cgimage_png(CGImageRef img, const char *path) {
    if (!img || !path || !*path) return 0;
    CFStringRef pstr = CFStringCreateWithCString(kCFAllocatorDefault, path, kCFStringEncodingUTF8);
    if (!pstr) return 0;
    CFURLRef url = CFURLCreateWithFileSystemPath(kCFAllocatorDefault, pstr, kCFURLPOSIXPathStyle, false);
    CFRelease(pstr);
    if (!url) return 0;
    CGImageDestinationRef dest = CGImageDestinationCreateWithURL(url, CFSTR("public.png"), 1, NULL);
    CFRelease(url);
    if (!dest) return 0;
    CGImageDestinationAddImage(dest, img, NULL);
    Boolean ok = CGImageDestinationFinalize(dest);
    CFRelease(dest);
    return ok ? 1 : 0;
}

static CGRect resolve_roi(int has_roi, int rx, int ry, int rw, int rh, int default_w, int default_h) {
    if (has_roi) return CGRectMake((CGFloat)rx, (CGFloat)ry, (CGFloat)rw, (CGFloat)rh);
    CGDirectDisplayID mid = CGMainDisplayID();
    size_t dw = CGDisplayPixelsWide(mid);
    size_t dh = CGDisplayPixelsHigh(mid);
    if (dw == 0 || dh == 0) { dw = 1280; dh = 800; }
    if (default_w <= 0 || default_h <= 0) {
        return CGRectMake(0, 0, (CGFloat)dw, (CGFloat)dh);
    }
    int w = (default_w < (int)dw) ? default_w : (int)dw;
    int h = (default_h < (int)dh) ? default_h : (int)dh;
    int x = ((int)dw - w) / 2;
    int y = ((int)dh - h) / 2;
    return CGRectMake((CGFloat)x, (CGFloat)y, (CGFloat)w, (CGFloat)h);
}

/* ------------------------------------------------------------------------- */
/* Mode 3: --av-sync                                                         */
/* ------------------------------------------------------------------------- */

#define MAX_EVENTS 256

typedef struct {
    AudioStreamBasicDescription asbd;
    double rate;
    double pip_times_ms[MAX_EVENTS];
    double pip_peaks[MAX_EVENTS];
    volatile int pip_count;
    double last_pip_ms;
    double max_overall_peak;
    /* Goertzel window state (5ms blocks = exact 5 cycles at 1 kHz / 48 kHz) */
    size_t win_len;
    size_t win_pos;
    double coeff;
    double s_prev;
    double s_prev2;
    double win_peak;
    int pip_active;
} AvSyncRxState;

static OSStatus avsync_rx_ioproc(AudioDeviceID dev,
                                 const AudioTimeStamp *inNow,
                                 const AudioBufferList *inInputData,
                                 const AudioTimeStamp *inInputTime,
                                 AudioBufferList *outOutputData,
                                 const AudioTimeStamp *inOutputTime,
                                 void *ctx) {
    (void)dev; (void)outOutputData; (void)inOutputTime;
    AvSyncRxState *st = (AvSyncRxState *)ctx;
    UInt32 n_frames = 0;
    if (inInputData && inInputData->mNumberBuffers > 0) {
        UInt32 n_ch = (st->asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved)
                        ? 1 : (st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2);
        UInt32 bpf = st->asbd.mBytesPerFrame > 0 ? st->asbd.mBytesPerFrame : n_ch * 4;
        n_frames = inInputData->mBuffers[0].mDataByteSize / bpf;
    }
    const AudioTimeStamp *ts = (inInputTime && (inInputTime->mFlags & kAudioTimeStampHostTimeValid))
                                 ? inInputTime : inNow;
    double buf_ms = host_to_ms((ts && (ts->mFlags & kAudioTimeStampHostTimeValid)) ? ts->mHostTime : now_host_ticks());
    UInt32 in_ch = st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2;

    for (UInt32 i = 0; i < n_frames; i++) {
        float vl = read_sample_as_float(inInputData, i, 0, &st->asbd);
        float vr = (in_ch > 1) ? read_sample_as_float(inInputData, i, 1, &st->asbd) : vl;
        float m = 0.5f * (vl + vr);
        if (fabsf(m) > st->win_peak) st->win_peak = fabsf(m);
        if (fabsf(m) > st->max_overall_peak) st->max_overall_peak = fabsf(m);

        double s = (double)m + st->coeff * st->s_prev - st->s_prev2;
        st->s_prev2 = st->s_prev;
        st->s_prev = s;
        st->win_pos++;

        if (st->win_pos >= st->win_len) {
            double omega = 2.0 * M_PI * 1000.0 / st->rate;
            double re = st->s_prev - st->s_prev2 * cos(omega);
            double im = st->s_prev2 * sin(omega);
            double mag = (2.0 / (double)st->win_len) * sqrt(re * re + im * im);
            double ev_ms = buf_ms + (((double)i - (double)st->win_len * 0.5) * 1000.0 / st->rate);

            /* Hysteresis rising-edge detector for 1 kHz pip: cannot miss straddling windows */
            if (!st->pip_active && mag > 0.05) {
                st->pip_active = 1;
                if ((ev_ms - st->last_pip_ms) >= 300.0 && st->pip_count < MAX_EVENTS) {
                    int idx = st->pip_count;
                    st->pip_times_ms[idx] = ev_ms;
                    st->pip_peaks[idx] = st->win_peak;
                    st->pip_count = idx + 1;
                    st->last_pip_ms = ev_ms;
                }
            } else if (st->pip_active && mag < 0.02) {
                st->pip_active = 0;
            }
            st->s_prev = 0.0;
            st->s_prev2 = 0.0;
            st->win_peak = 0.0;
            st->win_pos = 0;
        }
    }
    return noErr;
}

static int mode_av_sync(int seconds, int has_roi, int rx, int ry, int rw, int rh, double req_rate, int force_rate) {
    if (seconds < 1) seconds = 1;
    if (seconds > 300) seconds = 300;
    if (req_rate != 44100.0 && req_rate != 48000.0) req_rate = 48000.0;

    AudioDeviceID in_dev = find_spdif_input_device();
    if (in_dev == kAudioDeviceUnknown) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"av-sync\",\"error\":\"no S/PDIF input device found\"}\n");
        return 1;
    }
    Float64 cur_in_rate = 0.0;
    int has_in_rate = ca_get_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &cur_in_rate);
    if (!has_in_rate || fabs(cur_in_rate - req_rate) > 1.0) {
        if (force_rate) {
            ca_set_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, req_rate);
            usleep(200000);
        } else {
            fprintf(stderr, "[ofc_optical_loopback] WARN: input rate=%.1f != requested %.1f; skipping dynamic rate switch (pass --force-rate to override)\n",
                    cur_in_rate, req_rate);
        }
    }
    char clock_name[128];
    UInt32 clock_id = 0;
    if (!select_input_clock_source(in_dev, 1, clock_name, sizeof(clock_name), &clock_id)) {
        snprintf(clock_name, sizeof(clock_name), "InternalClock (device-default)");
    }

    AvSyncRxState rx_st;
    memset(&rx_st, 0, sizeof(rx_st));
    ca_get_stream_asbd(in_dev, kAudioDevicePropertyScopeInput, &rx_st.asbd);
    rx_st.rate = (rx_st.asbd.mSampleRate > 1000.0) ? rx_st.asbd.mSampleRate : req_rate;
    rx_st.win_len = (size_t)(0.005 * rx_st.rate);
    if (rx_st.win_len < 64) rx_st.win_len = 64;
    rx_st.coeff = 2.0 * cos(2.0 * M_PI * 1000.0 / rx_st.rate);
    rx_st.last_pip_ms = -1e9;

    AudioDeviceIOProcID rx_id = NULL;
    if (AudioDeviceCreateIOProcID(in_dev, avsync_rx_ioproc, &rx_st, &rx_id) != noErr ||
        AudioDeviceStart(in_dev, rx_id) != noErr) {
        if (rx_id) AudioDeviceDestroyIOProcID(in_dev, rx_id);
        fprintf(stdout, "{\"ok\":false,\"mode\":\"av-sync\",\"error\":\"failed to start S/PDIF input\"}\n");
        return 1;
    }

    CGRect roi = resolve_roi(has_roi, rx, ry, rw, rh, 160, 160);
    const char *api = "unknown";
    double flash_times_ms[MAX_EVENTS];
    int flash_count = 0;
    double prev_luma = -1.0;
    double prev2_luma = -1.0;
    int flash_armed = 1;
    double last_flash_ms = -1e9;
    int frames_captured = 0;

    double start_ms = host_to_ms(now_host_ticks());
    double end_ms = start_ms + (double)seconds * 1000.0;

    while (!g_stop) {
        double t0 = host_to_ms(now_host_ticks());
        if (t0 >= end_ms) break;
        CGImageRef img = capture_screen_rect(roi, &api);
        double t1 = host_to_ms(now_host_ticks());
        if (img) {
            double luma = 0.0;
            if (compute_image_luma_grid(img, 16, 16, NULL, &luma)) {
                frames_captured++;
                double sample_ms = 0.5 * (t0 + t1);
                if (prev_luma >= 0.0) {
                    double jump1 = luma - prev_luma;
                    double jump2 = (prev2_luma >= 0.0) ? (luma - prev2_luma) : jump1;
                    if (flash_armed && (jump1 > 120.0 || jump2 > 120.0) &&
                        (sample_ms - last_flash_ms) >= 300.0 && flash_count < MAX_EVENTS) {
                        flash_times_ms[flash_count++] = sample_ms;
                        last_flash_ms = sample_ms;
                        flash_armed = 0;
                    } else if (!flash_armed && (luma < 100.0 || (prev_luma - luma) > 60.0)) {
                        flash_armed = 1;
                    }
                }
                prev2_luma = prev_luma;
                prev_luma = luma;
            }
            CGImageRelease(img);
        }
        /* Target ~80 Hz (12.5 ms period) */
        double elapsed_ms = host_to_ms(now_host_ticks()) - t0;
        double sleep_us = (12.5 - elapsed_ms) * 1000.0;
        if (sleep_us > 500.0) usleep((useconds_t)sleep_us);
    }

    double actual_dur_s = (host_to_ms(now_host_ticks()) - start_ms) / 1000.0;
    AudioDeviceStop(in_dev, rx_id);
    AudioDeviceDestroyIOProcID(in_dev, rx_id);

    int pip_count = rx_st.pip_count;
    int pip_used[MAX_EVENTS];
    memset(pip_used, 0, sizeof(pip_used));

    double offsets_ms[MAX_EVENTS];
    double pair_t_s[MAX_EVENTS];
    int paired_count = 0;
    for (int i = 0; i < flash_count; i++) {
        int best_j = -1;
        double best_abs = 500.0;
        double best_dt = 0.0;
        for (int j = 0; j < pip_count; j++) {
            if (pip_used[j]) continue;
            double dt = rx_st.pip_times_ms[j] - flash_times_ms[i];
            if (fabs(dt) < best_abs) {
                best_abs = fabs(dt);
                best_dt = dt;
                best_j = j;
            }
        }
        if (best_j >= 0) {
            pip_used[best_j] = 1;
            offsets_ms[paired_count] = best_dt;
            pair_t_s[paired_count] = (flash_times_ms[i] - start_ms) / 1000.0;
            paired_count++;
        }
    }

    double mean = 0.0, vmin = 0.0, vmax = 0.0, stddev = 0.0, drift_ms_per_min = 0.0;
    if (paired_count > 0) {
        vmin = vmax = offsets_ms[0];
        double sum = 0.0;
        for (int i = 0; i < paired_count; i++) {
            sum += offsets_ms[i];
            if (offsets_ms[i] < vmin) vmin = offsets_ms[i];
            if (offsets_ms[i] > vmax) vmax = offsets_ms[i];
        }
        mean = sum / (double)paired_count;
        double vs = 0.0;
        for (int i = 0; i < paired_count; i++) {
            double d = offsets_ms[i] - mean;
            vs += d * d;
        }
        stddev = sqrt(vs / (double)paired_count);
        if (paired_count >= 2) {
            double tm = 0.0;
            for (int i = 0; i < paired_count; i++) tm += pair_t_s[i];
            tm /= (double)paired_count;
            double num = 0.0, den = 0.0;
            for (int i = 0; i < paired_count; i++) {
                double dx = pair_t_s[i] - tm;
                num += dx * (offsets_ms[i] - mean);
                den += dx * dx;
            }
            if (den > 1e-6) drift_ms_per_min = (num / den) * 60.0;
        }
    }

    int loopback_detected = (pip_count > 0 && rx_st.max_overall_peak >= 0.01);
    double capture_hz = (actual_dur_s > 0.05) ? ((double)frames_captured / actual_dur_s) : 0.0;

    FILE *fp = stdout;
    fprintf(fp, "{\"ok\":true,\"version\":\"%s\",\"mode\":\"av-sync\",", OFC_OPTICAL_VERSION);
    fprintf(fp, "\"flash_count\":%d,\"pip_count\":%d,\"paired_count\":%d,",
            flash_count, pip_count, paired_count);
    fputs("\"offsets_ms\":[", fp);
    for (int i = 0; i < paired_count; i++) {
        if (i > 0) fputc(',', fp);
        fprintf(fp, "%.2f", sanitize_finite(offsets_ms[i]));
    }
    fprintf(fp, "],\"av_sync_mean_ms\":%.2f,\"av_sync_min_ms\":%.2f,"
                "\"av_sync_max_ms\":%.2f,\"av_sync_stddev_ms\":%.2f,"
                "\"drift_ms_per_min\":%.2f,\"loopback_detected\":%s,",
            sanitize_finite(mean), sanitize_finite(vmin), sanitize_finite(vmax),
            sanitize_finite(stddev), sanitize_finite(drift_ms_per_min),
            loopback_detected ? "true" : "false");
    fprintf(fp, "\"roi\":{\"x\":%.0f,\"y\":%.0f,\"w\":%.0f,\"h\":%.0f},",
            roi.origin.x, roi.origin.y, roi.size.width, roi.size.height);
    fprintf(fp, "\"rate\":%.0f,\"capture_api\":\"%s\",\"capture_hz_actual\":%.1f,",
            rx_st.rate, api, sanitize_finite(capture_hz));
    fputs("\"flash_times_ms\":[", fp);
    for (int i = 0; i < flash_count; i++) {
        if (i > 0) fputc(',', fp);
        fprintf(fp, "%.2f", sanitize_finite(flash_times_ms[i] - start_ms));
    }
    fputs("],\"pip_times_ms\":[", fp);
    for (int i = 0; i < pip_count; i++) {
        if (i > 0) fputc(',', fp);
        fprintf(fp, "%.2f", sanitize_finite(rx_st.pip_times_ms[i] - start_ms));
    }
    fputs("],\"rx_asbd\":", fp);
    json_print_asbd(fp, &rx_st.asbd);
    fputs("}\n", fp);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Mode 4: --monitor (passive S/PDIF continuity monitor)                     */
/* ------------------------------------------------------------------------- */

typedef struct {
    double sq_l;
    double sq_r;
    double peak;
    uint64_t frames;
    uint64_t dropouts;
    double first_st;
    double last_st;
    double last_end_st;
    int has_st;
    uint64_t first_host;
    uint64_t last_host;
    int has_host;
} MonitorBucket;

typedef struct {
    AudioStreamBasicDescription asbd;
    MonitorBucket buckets[2];
    volatile int active_idx;
    double expected_next_st;
    int has_prev_st;
} MonitorState;

static OSStatus monitor_rx_ioproc(AudioDeviceID dev,
                                  const AudioTimeStamp *inNow,
                                  const AudioBufferList *inInputData,
                                  const AudioTimeStamp *inInputTime,
                                  AudioBufferList *outOutputData,
                                  const AudioTimeStamp *inOutputTime,
                                  void *ctx) {
    (void)dev; (void)outOutputData; (void)inOutputTime;
    MonitorState *st = (MonitorState *)ctx;
    int idx = st->active_idx & 1;
    MonitorBucket *b = &st->buckets[idx];

    UInt32 n_frames = 0;
    if (inInputData && inInputData->mNumberBuffers > 0) {
        UInt32 n_ch = (st->asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved)
                        ? 1 : (st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2);
        UInt32 bpf = st->asbd.mBytesPerFrame > 0 ? st->asbd.mBytesPerFrame : n_ch * 4;
        n_frames = inInputData->mBuffers[0].mDataByteSize / bpf;
    }

    const AudioTimeStamp *ts = (inInputTime && (inInputTime->mFlags & kAudioTimeStampHostTimeValid))
                                 ? inInputTime : inNow;
    uint64_t ht = (ts && (ts->mFlags & kAudioTimeStampHostTimeValid)) ? ts->mHostTime : now_host_ticks();
    if (!b->has_host) { b->has_host = 1; b->first_host = ht; }
    b->last_host = ht;

    if (inInputTime && (inInputTime->mFlags & kAudioTimeStampSampleTimeValid)) {
        double smt = inInputTime->mSampleTime;
        if (st->has_prev_st && fabs(smt - st->expected_next_st) > 1.5) b->dropouts++;
        st->has_prev_st = 1;
        st->expected_next_st = smt + (double)n_frames;
        if (!b->has_st) { b->has_st = 1; b->first_st = smt; }
        b->last_st = smt;
        b->last_end_st = smt + (double)n_frames;
    }

    UInt32 in_ch = st->asbd.mChannelsPerFrame > 0 ? st->asbd.mChannelsPerFrame : 2;
    for (UInt32 i = 0; i < n_frames; i++) {
        float vl = read_sample_as_float(inInputData, i, 0, &st->asbd);
        float vr = (in_ch > 1) ? read_sample_as_float(inInputData, i, 1, &st->asbd) : vl;
        b->sq_l += (double)vl * (double)vl;
        b->sq_r += (double)vr * (double)vr;
        double a = fmax(fabs((double)vl), fabs((double)vr));
        if (a > b->peak) b->peak = a;
    }
    b->frames += n_frames;
    return noErr;
}

typedef struct {
    double t_s;
    double rx_rms_l;
    double rx_rms_r;
    double rx_peak;
    int active;
    uint64_t dropouts;
    double mSampleTime_delta;
    double sample_rate_actual;
} MonitorSample;

static void write_monitor_json(FILE *fp, const char *in_name, const char *clock_name,
                               double req_rate, const AudioStreamBasicDescription *asbd,
                               int interval_s, const MonitorSample *samples, size_t n_samples) {
    fprintf(fp, "{\"ok\":true,\"version\":\"%s\",\"mode\":\"monitor\",\"interval_s\":%d,"
                "\"requested_rate\":%.0f,\"input_device\":",
            OFC_OPTICAL_VERSION, interval_s, req_rate);
    json_print_escaped(fp, in_name);
    fputs(",\"clock_source\":", fp);
    json_print_escaped(fp, clock_name);
    fputs(",\"rx_asbd\":", fp);
    json_print_asbd(fp, asbd);
    fputs(",\"samples\":[", fp);
    for (size_t i = 0; i < n_samples; i++) {
        const MonitorSample *s = &samples[i];
        if (i > 0) fputc(',', fp);
        fprintf(fp, "{\"t_s\":%.2f,\"rx_rms_l\":%.6f,\"rx_rms_r\":%.6f,\"rx_peak\":%.6f,"
                    "\"active\":%s,\"dropouts\":%llu,\"mSampleTime_delta\":%.1f,"
                    "\"sample_rate_actual\":%.2f}",
                sanitize_finite(s->t_s), sanitize_finite(s->rx_rms_l),
                sanitize_finite(s->rx_rms_r), sanitize_finite(s->rx_peak),
                s->active ? "true" : "false", (unsigned long long)s->dropouts,
                sanitize_finite(s->mSampleTime_delta), sanitize_finite(s->sample_rate_actual));
    }
    fprintf(fp, "],\"sample_count\":%lu}\n", (unsigned long)n_samples);
}

static int mode_monitor(int seconds, int interval_s, const char *out_path, double req_rate, int force_rate) {
    if (interval_s < 1) interval_s = 1;
    if (interval_s > 3600) interval_s = 3600;
    if (req_rate != 44100.0 && req_rate != 48000.0) req_rate = 48000.0;

    AudioDeviceID in_dev = find_spdif_input_device();
    if (in_dev == kAudioDeviceUnknown) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"monitor\",\"error\":\"no S/PDIF input device found\"}\n");
        return 1;
    }
    char in_name[256];
    ca_get_device_name(in_dev, in_name, sizeof(in_name));
    /* Passive: do NOT touch output device! Only switch input rate when --force-rate is given. */
    Float64 cur_in_rate = 0.0;
    int has_in_rate = ca_get_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, &cur_in_rate);
    if (!has_in_rate || fabs(cur_in_rate - req_rate) > 1.0) {
        if (force_rate) {
            ca_set_f64(in_dev, kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, req_rate);
        } else {
            fprintf(stderr, "[ofc_optical_loopback] WARN: input rate=%.1f != requested %.1f; skipping dynamic rate switch (pass --force-rate to override)\n",
                    cur_in_rate, req_rate);
        }
    }
    char clock_name[128];
    UInt32 clock_id = 0;
    if (!select_input_clock_source(in_dev, 1, clock_name, sizeof(clock_name), &clock_id)) {
        snprintf(clock_name, sizeof(clock_name), "InternalClock (device-default)");
    }

    MonitorState st;
    memset(&st, 0, sizeof(st));
    ca_get_stream_asbd(in_dev, kAudioDevicePropertyScopeInput, &st.asbd);

    AudioDeviceIOProcID rx_id = NULL;
    if (AudioDeviceCreateIOProcID(in_dev, monitor_rx_ioproc, &st, &rx_id) != noErr ||
        AudioDeviceStart(in_dev, rx_id) != noErr) {
        if (rx_id) AudioDeviceDestroyIOProcID(in_dev, rx_id);
        fprintf(stdout, "{\"ok\":false,\"mode\":\"monitor\",\"error\":\"failed to start S/PDIF input\"}\n");
        return 1;
    }

    size_t cap = 1024;
    size_t n_samples = 0;
    MonitorSample *samples = (MonitorSample *)calloc(cap, sizeof(MonitorSample));
    double start_ms = host_to_ms(now_host_ticks());
    double next_ms = start_ms + (double)interval_s * 1000.0;
    double end_ms = (seconds > 0) ? (start_ms + (double)seconds * 1000.0) : 0.0;

    while (!g_stop) {
        usleep(100000);
        double cur_ms = host_to_ms(now_host_ticks());
        int hit_end = (end_ms > 0.0 && cur_ms >= end_ms);
        if (cur_ms >= next_ms || hit_end || g_stop) {
            int old_idx = st.active_idx & 1;
            int new_idx = old_idx ^ 1;
            memset(&st.buckets[new_idx], 0, sizeof(MonitorBucket));
            __sync_synchronize();
            st.active_idx = new_idx;
            /* Brief pause for in-flight callback to finish writing old bucket */
            usleep(15000);
            MonitorBucket b = st.buckets[old_idx];
            if (b.frames > 0 || hit_end || cur_ms >= next_ms) {
                MonitorSample ms;
                ms.t_s = (cur_ms - start_ms) / 1000.0;
                ms.rx_rms_l = (b.frames > 0) ? sqrt(b.sq_l / (double)b.frames) : 0.0;
                ms.rx_rms_r = (b.frames > 0) ? sqrt(b.sq_r / (double)b.frames) : 0.0;
                ms.rx_peak = b.peak;
                ms.active = (b.peak >= 0.002);
                ms.dropouts = b.dropouts;
                ms.mSampleTime_delta = b.has_st ? (b.last_end_st - b.first_st) : (double)b.frames;
                double dt_s = b.has_host ? ((host_to_ms(b.last_host) - host_to_ms(b.first_host)) / 1000.0) : 0.0;
                double st_rate_span = b.has_st ? (b.last_st - b.first_st) : 0.0;
                ms.sample_rate_actual = (b.has_st && dt_s > 0.1 && st_rate_span > 0.0)
                                        ? (st_rate_span / dt_s) : st.asbd.mSampleRate;
                if (n_samples >= cap) {
                    cap *= 2;
                    MonitorSample *ns = (MonitorSample *)realloc(samples, cap * sizeof(MonitorSample));
                    if (ns) samples = ns;
                }
                if (n_samples < cap) samples[n_samples++] = ms;
            }
            next_ms += (double)interval_s * 1000.0;
            if (hit_end) break;
        }
    }

    AudioDeviceStop(in_dev, rx_id);
    AudioDeviceDestroyIOProcID(in_dev, rx_id);

    if (out_path && *out_path) {
        char tmp_path[1024];
        snprintf(tmp_path, sizeof(tmp_path), "%s.tmp.%d", out_path, (int)getpid());
        FILE *ofp = fopen(tmp_path, "w");
        if (ofp) {
            write_monitor_json(ofp, in_name, clock_name, req_rate, &st.asbd, interval_s, samples, n_samples);
            fclose(ofp);
            rename(tmp_path, out_path);
        }
    }
    write_monitor_json(stdout, in_name, clock_name, req_rate, &st.asbd, interval_s, samples, n_samples);
    free(samples);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Mode 5: --screen-hash                                                     */
/* ------------------------------------------------------------------------- */

static int mode_screen_hash(int has_roi, int rx, int ry, int rw, int rh, const char *out_png) {
    CGRect roi = resolve_roi(has_roi, rx, ry, rw, rh, 0, 0);
    const char *api = "unknown";
    CGImageRef img = capture_screen_rect(roi, &api);
    if (!img) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"screen-hash\",\"error\":\"screen capture failed\"}\n");
        return 1;
    }

    const int gw = 64, gh = 36;
    uint8_t grid[64 * 36];
    double mean = 0.0;
    if (!compute_image_luma_grid(img, gw, gh, grid, &mean)) {
        CGImageRelease(img);
        fprintf(stdout, "{\"ok\":false,\"mode\":\"screen-hash\",\"error\":\"luma grid failed\"}\n");
        return 1;
    }

    uint8_t g8[8 * 8];
    double m8 = 0.0;
    compute_image_luma_grid(img, 8, 8, g8, &m8);
    uint64_t ahash = 0;
    for (int i = 0; i < 64; i++) {
        if ((double)g8[i] >= m8) ahash |= (1ULL << (63 - i));
    }

    uint8_t vmin = 255, vmax = 0;
    for (int i = 0; i < gw * gh; i++) {
        if (grid[i] < vmin) vmin = grid[i];
        if (grid[i] > vmax) vmax = grid[i];
    }

    int png_saved = 0;
    if (out_png && *out_png) {
        png_saved = save_cgimage_png(img, out_png);
    }
    CGImageRelease(img);

    FILE *fp = stdout;
    fprintf(fp, "{\"ok\":true,\"version\":\"%s\",\"mode\":\"screen-hash\",\"capture_api\":\"%s\",",
            OFC_OPTICAL_VERSION, api);
    fprintf(fp, "\"roi\":{\"x\":%.0f,\"y\":%.0f,\"w\":%.0f,\"h\":%.0f},",
            roi.origin.x, roi.origin.y, roi.size.width, roi.size.height);
    fprintf(fp, "\"grid_w\":%d,\"grid_h\":%d,\"mean_luma\":%.2f,\"min_luma\":%u,\"max_luma\":%u,",
            gw, gh, sanitize_finite(mean), (unsigned)vmin, (unsigned)vmax);
    fprintf(fp, "\"ahash\":\"%016llx\",", (unsigned long long)ahash);
    fprintf(fp, "\"png_saved\":%s,\"png_path\":", png_saved ? "true" : "false");
    if (out_png && *out_png) json_print_escaped(fp, out_png); else fputs("null", fp);
    fputs(",\"luma_grid\":[", fp);
    for (int y = 0; y < gh; y++) {
        if (y > 0) fputc(',', fp);
        fputc('[', fp);
        for (int x = 0; x < gw; x++) {
            if (x > 0) fputc(',', fp);
            fprintf(fp, "%u", (unsigned)grid[y * gw + x]);
        }
        fputc(']', fp);
    }
    fputs("]}\n", fp);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Mode 6: --set-route spdf|ispk                                             */
/* ------------------------------------------------------------------------- */

static int mode_set_route(const char *route_arg) {
    if (!route_arg || (strcmp(route_arg, "spdf") != 0 && strcmp(route_arg, "ispk") != 0)) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"set-route\",\"error\":\"expected spdf or ispk\"}\n");
        return 2;
    }
    UInt32 want = (strcmp(route_arg, "spdf") == 0) ? FCC_SPDF : FCC_ISPK;
    AudioDeviceID out_dev = find_output_device();
    if (out_dev == kAudioDeviceUnknown) {
        fprintf(stdout, "{\"ok\":false,\"mode\":\"set-route\",\"error\":\"output device missing\"}\n");
        return 1;
    }
    UInt32 prev = 0;
    ca_get_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, &prev);
    char prev_str[5];
    fourcc_to_str(prev, prev_str);

    int set_ok = ca_set_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, want);
    if (want == FCC_SPDF) {
        ca_set_mute(out_dev, kAudioDevicePropertyScopeOutput, 0);
        ca_set_volume(out_dev, kAudioDevicePropertyScopeOutput, 1.0f);
    }

    int restarted_ca = 0;
    if (prev != want) {
        usleep(500000);
        /* Gentle restart clears 10.8.5 PPC coreaudiod IOThread stall after ssrc change. */
        int krc = system("/usr/bin/killall coreaudiod >/dev/null 2>&1");
        (void)krc;
        restarted_ca = 1;
        for (int i = 0; i < 30; i++) {
            usleep(150000);
            AudioDeviceID d2 = find_output_device();
            if (d2 != kAudioDeviceUnknown) {
                UInt32 chk = 0;
                if (ca_get_u32(d2, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, &chk)) {
                    out_dev = d2;
                    break;
                }
            }
        }
    }

    UInt32 cur = 0;
    int got_cur = ca_get_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, &cur);
    if ((!got_cur || cur != want) && set_ok) {
        /* If coreaudiod reload reverted ssrc while idle, re-apply once directly. */
        ca_set_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, want);
        if (want == FCC_SPDF) {
            ca_set_mute(out_dev, kAudioDevicePropertyScopeOutput, 0);
            ca_set_volume(out_dev, kAudioDevicePropertyScopeOutput, 1.0f);
        }
        usleep(300000);
        got_cur = ca_get_u32(out_dev, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput, 0, &cur);
    }
    char cur_str[5];
    fourcc_to_str(cur, cur_str);
    int ok = (got_cur && cur == want);
    fprintf(stdout,
        "{\"ok\":%s,\"version\":\"%s\",\"mode\":\"set-route\","
        "\"previous_route\":\"%s\",\"requested_route\":\"%s\",\"active_route\":\"%s\","
        "\"set_called_ok\":%s,\"restarted_coreaudiod\":%s,\"speaker_muted_by_spdf\":%s}\n",
        ok ? "true" : "false", OFC_OPTICAL_VERSION,
        prev_str, route_arg, cur_str,
        set_ok ? "true" : "false",
        restarted_ca ? "true" : "false",
        (cur == FCC_SPDF) ? "true" : "false");
    return ok ? 0 : 1;
}

/* ------------------------------------------------------------------------- */
/* CLI                                                                       */
/* ------------------------------------------------------------------------- */

static void print_usage(FILE *fp) {
    fprintf(fp,
        "ofc_optical_loopback v%s — Native PPC32 Optical S/PDIF Loopback & A/V Sync Tool\n"
        "Usage:\n"
        "  ofc_optical_loopback --probe\n"
        "  ofc_optical_loopback --set-route spdf|ispk\n"
        "  ofc_optical_loopback --loopback-test [--seconds 5] [--rate 44100|48000] [--restore-route] [--force-spdf-route] [--force-rate]\n"
        "  ofc_optical_loopback --av-sync [--seconds 12] [--roi x,y,w,h] [--rate 44100|48000] [--force-rate]\n"
        "  ofc_optical_loopback --monitor [--seconds N] [--interval 10] [--out path.json] [--rate 44100|48000] [--force-rate]\n"
        "  ofc_optical_loopback --screen-hash [--roi x,y,w,h] [--out path.png]\n"
        "  ofc_optical_loopback --help\n",
        OFC_OPTICAL_VERSION
    );
}

int main(int argc, char **argv) {
    signal(SIGINT, on_stop_signal);
    signal(SIGTERM, on_stop_signal);
    mach_timebase_info(&g_tb);

    const char *mode = NULL;
    int seconds = -1;
    int interval_s = 10;
    double rate = 48000.0;
    int restore_route = 0;
    int force_spdf_route = 0;
    int force_rate = 0;
    int has_roi = 0, rx = 0, ry = 0, rw = 0, rh = 0;
    const char *out_path = NULL;
    const char *route_arg = NULL;

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (strcmp(a, "--help") == 0 || strcmp(a, "-h") == 0) {
            print_usage(stdout);
            return 0;
        } else if (strcmp(a, "--probe") == 0 ||
                   strcmp(a, "--loopback-test") == 0 ||
                   strcmp(a, "--av-sync") == 0 ||
                   strcmp(a, "--monitor") == 0 ||
                   strcmp(a, "--screen-hash") == 0) {
            mode = a;
        } else if (strcmp(a, "--set-route") == 0 && i + 1 < argc) {
            mode = "--set-route";
            route_arg = argv[++i];
        } else if (strcmp(a, "--seconds") == 0 && i + 1 < argc) {
            seconds = atoi(argv[++i]);
        } else if (strcmp(a, "--interval") == 0 && i + 1 < argc) {
            interval_s = atoi(argv[++i]);
        } else if (strcmp(a, "--rate") == 0 && i + 1 < argc) {
            rate = atof(argv[++i]);
        } else if (strcmp(a, "--restore-route") == 0) {
            restore_route = 1;
        } else if (strcmp(a, "--force-spdf-route") == 0) {
            force_spdf_route = 1;
        } else if (strcmp(a, "--force-rate") == 0) {
            force_rate = 1;
        } else if (strcmp(a, "--roi") == 0 && i + 1 < argc) {
            if (!parse_roi(argv[++i], &rx, &ry, &rw, &rh)) {
                fprintf(stderr, "Invalid --roi format (expected x,y,w,h)\n");
                return 2;
            }
            has_roi = 1;
        } else if (strcmp(a, "--out") == 0 && i + 1 < argc) {
            out_path = argv[++i];
        } else {
            fprintf(stderr, "Unknown argument: %s\n", a);
            print_usage(stderr);
            return 2;
        }
    }

    if (!mode) {
        print_usage(stderr);
        return 2;
    }
    if (strcmp(mode, "--probe") == 0) return mode_probe();
    if (strcmp(mode, "--set-route") == 0) return mode_set_route(route_arg);
    if (strcmp(mode, "--loopback-test") == 0) {
        return mode_loopback_test(seconds > 0 ? seconds : 5, rate, restore_route, force_spdf_route, force_rate);
    }
    if (strcmp(mode, "--av-sync") == 0) {
        return mode_av_sync(seconds > 0 ? seconds : 12, has_roi, rx, ry, rw, rh, rate, force_rate);
    }
    if (strcmp(mode, "--monitor") == 0) {
        return mode_monitor(seconds > 0 ? seconds : 0, interval_s, out_path, rate, force_rate);
    }
    if (strcmp(mode, "--screen-hash") == 0) {
        return mode_screen_hash(has_roi, rx, ry, rw, rh, out_path);
    }
    return 2;
}
