/*
 * Native PowerPC (ppc32, G4/G5 AltiVec) implementation of Apple's
 * VideoDecodeAcceleration.framework (VDA) backed by libavcodec 60 H.264.
 *
 * Compatible with Mac OS X 10.8.5-OFC1 and OFC-Net (AppleVDADecoder).
 * Dynamically loads libavcodec.60.dylib on demand inside VDADecoderCreate
 * so linking/loading this framework never fails for non-video processes.
 */

#include <CoreFoundation/CoreFoundation.h>
#include <CoreVideo/CoreVideo.h>
#include <dlfcn.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#ifdef __ALTIVEC__
#include <altivec.h>
#endif

/* Public VDA error & flag constants (TN2267) */
enum {
  kVDADecoderNoErr = 0,
  kVDADecoderHardwareNotSupportedErr = -12470,
  kVDADecoderFormatNotSupportedErr = -12471,
  kVDADecoderConfigurationError = -12472,
  kVDADecoderDecoderFailedErr = -12473
};

enum {
  kVDADecodeInfo_Asynchronous = 1UL << 0,
  kVDADecodeInfo_FrameDropped = 1UL << 1
};

enum {
  kVDADecoderDecodeFlags_DontEmitFrame = 1UL << 0
};

enum {
  kVDADecoderFlush_EmitFrames = 1UL << 0
};

#ifndef kCVPixelFormatType_422YpCbCr8
#define kCVPixelFormatType_422YpCbCr8 0x32767579U /* '2vuy' */
#endif
#ifndef kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
#define kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange 0x34323076U /* '420v' */
#endif
#ifndef kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
#define kCVPixelFormatType_420YpCbCr8BiPlanarFullRange 0x34323066U /* '420f' */
#endif
#ifndef paramErr
#define paramErr (-50)
#endif
#ifndef memFullErr
#define memFullErr (-108)
#endif

#define VDA_FOURCC_AVC1 0x61766331U /* 'avc1' */
#define VDA_AV_CODEC_ID_H264 27
#define VDA_AV_PIX_FMT_YUV420P 0
#define VDA_AV_PIX_FMT_YUVJ420P 12
#define VDA_AV_INPUT_BUFFER_PADDING_SIZE 64
#define VDA_AVERROR_EAGAIN (-35) /* Darwin EAGAIN = 35 */
#define VDA_AVERROR_EOF (-541478725) /* FFERRTAG('E','O','F',' ') */
#define VDA_FRAMEINFO_SLOTS 256

/* Exported CFStringRef constants (exact parity with x86_64/i386 VDA binary) */
__attribute__((visibility("default")))
const CFStringRef kVDADecoderConfiguration_Height = CFSTR("height");
__attribute__((visibility("default")))
const CFStringRef kVDADecoderConfiguration_Width = CFSTR("width");
__attribute__((visibility("default")))
const CFStringRef kVDADecoderConfiguration_SourceFormat = CFSTR("format");
__attribute__((visibility("default")))
const CFStringRef kVDADecoderConfiguration_avcCData = CFSTR("avcC");
__attribute__((visibility("default")))
const CFStringRef kVDADecoderConfiguration_forceSW = CFSTR("forceSW");
__attribute__((visibility("default")))
const CFStringRef mykVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder =
    CFSTR("RequireHardwareAcceleratedVideoDecoder");

typedef void (*VDADecoderOutputCallbackFn)(void* decompressionOutputRefCon,
                                           CFDictionaryRef frameInfo,
                                           OSStatus status,
                                           uint32_t infoFlags,
                                           CVImageBufferRef imageBuffer);

typedef struct OpaqueVDADecoder* VDADecoder;

/* Use real FFmpeg 6.0 headers so struct offsets are 100% ABI-exact. */
#include <libavcodec/avcodec.h>
#include <libavutil/frame.h>
#include <libavutil/mem.h>

/* Runtime-loaded libavcodec + libavutil dispatch table */
typedef struct {
  int loaded;
  void* libatomic;
  void* libavutil;
  void* libavcodec;

  const AVCodec* (*avcodec_find_decoder)(enum AVCodecID id);
  AVCodecContext* (*avcodec_alloc_context3)(const AVCodec* codec);
  int (*avcodec_open2)(AVCodecContext* avctx, const AVCodec* codec,
                       AVDictionary** options);
  int (*avcodec_send_packet)(AVCodecContext* avctx, const AVPacket* avpkt);
  int (*avcodec_receive_frame)(AVCodecContext* avctx, AVFrame* frame);
  void (*avcodec_flush_buffers)(AVCodecContext* avctx);
  void (*avcodec_free_context)(AVCodecContext** avctx);

  AVPacket* (*av_packet_alloc)(void);
  void (*av_packet_free)(AVPacket** pkt);
  void (*av_packet_unref)(AVPacket* pkt);
  AVFrame* (*av_frame_alloc)(void);
  void (*av_frame_free)(AVFrame** frame);
  void (*av_frame_unref)(AVFrame* frame);
  void* (*av_malloc)(size_t size);
  void (*av_free)(void* ptr);
} FFmpegAPI;

/* Runtime-loaded IOSurface + CVPixelBuffer IOSurface helpers */
typedef void* IOSurfaceRefCompat;
typedef struct {
  int loaded;
  void* iosurface_fw;
  CVReturn (*cv_create_with_iosurface)(CFAllocatorRef allocator,
                                       IOSurfaceRefCompat surface,
                                       CFDictionaryRef pixelBufferAttributes,
                                       CVPixelBufferRef* pixelBufferOut);
  IOSurfaceRefCompat (*cv_get_iosurface)(CVPixelBufferRef pixelBuffer);
  IOSurfaceRefCompat (*io_create)(CFDictionaryRef properties);
  IOReturn (*io_lock)(IOSurfaceRefCompat buffer, uint32_t options,
                      uint32_t* seed);
  IOReturn (*io_unlock)(IOSurfaceRefCompat buffer, uint32_t options,
                        uint32_t* seed);
  void* (*io_get_base_addr)(IOSurfaceRefCompat buffer);
  size_t (*io_get_bytes_per_row)(IOSurfaceRefCompat buffer);
  CFStringRef k_width;
  CFStringRef k_height;
  CFStringRef k_bpe;
  CFStringRef k_bpr;
  CFStringRef k_pixfmt;
  CFStringRef k_global;
  CFStringRef k_cv_iosurface_props;
} IOSurfaceAPI;

static pthread_mutex_t g_loader_lock = PTHREAD_MUTEX_INITIALIZER;
static FFmpegAPI g_ff;
static IOSurfaceAPI g_io;

static void* try_preload_sibling_local(const char* dir, const char* name) {
  char path[1024];
  int n = snprintf(path, sizeof(path), "%s/%s", dir, name);
  if (n > 0 && n < (int)sizeof(path)) {
    return dlopen(path, RTLD_NOW | RTLD_GLOBAL);
  }
  return NULL;
}

static int try_load_ffmpeg_from_dir(const char* dir) {
  if (!dir || !dir[0]) return 0;
  char codec_path[1024];
  int n = snprintf(codec_path, sizeof(codec_path), "%s/libavcodec.60.dylib", dir);
  if (n <= 0 || n >= (int)sizeof(codec_path)) return 0;

  /* Preload libatomic & libavutil from the same directory into locals so a
   * failed directory never pollutes g_ff handles for subsequent candidates. */
  void* la = g_ff.libatomic ? g_ff.libatomic
                            : try_preload_sibling_local(dir, "libatomic.1.dylib");
  void* lu = g_ff.libavutil ? g_ff.libavutil
                            : try_preload_sibling_local(dir, "libavutil.58.dylib");

  void* hc = dlopen(codec_path, RTLD_NOW | RTLD_LOCAL);
  if (!hc) return 0;
  void* hu = lu ? lu : hc;

  FFmpegAPI tmp;
  memset(&tmp, 0, sizeof(tmp));
  tmp.libatomic = la;
  tmp.libavutil = lu;
  tmp.libavcodec = hc;

#define LOAD_SYM(dst, handle, sym)                                            \
  do {                                                                        \
    (dst) = dlsym((handle), (sym));                                           \
    if (!(dst)) {                                                             \
      dlclose(hc);                                                            \
      return 0;                                                               \
    }                                                                         \
  } while (0)

  LOAD_SYM(tmp.avcodec_find_decoder, hc, "avcodec_find_decoder");
  LOAD_SYM(tmp.avcodec_alloc_context3, hc, "avcodec_alloc_context3");
  LOAD_SYM(tmp.avcodec_open2, hc, "avcodec_open2");
  LOAD_SYM(tmp.avcodec_send_packet, hc, "avcodec_send_packet");
  LOAD_SYM(tmp.avcodec_receive_frame, hc, "avcodec_receive_frame");
  LOAD_SYM(tmp.avcodec_flush_buffers, hc, "avcodec_flush_buffers");
  LOAD_SYM(tmp.avcodec_free_context, hc, "avcodec_free_context");

  LOAD_SYM(tmp.av_packet_alloc, hc, "av_packet_alloc");
  LOAD_SYM(tmp.av_packet_free, hc, "av_packet_free");
  LOAD_SYM(tmp.av_packet_unref, hc, "av_packet_unref");
  LOAD_SYM(tmp.av_frame_alloc, hu, "av_frame_alloc");
  LOAD_SYM(tmp.av_frame_free, hu, "av_frame_free");
  LOAD_SYM(tmp.av_frame_unref, hu, "av_frame_unref");
  LOAD_SYM(tmp.av_malloc, hu, "av_malloc");
  LOAD_SYM(tmp.av_free, hu, "av_free");
#undef LOAD_SYM

  tmp.loaded = 1;
  g_ff = tmp;
  return 1;
}

static int ensure_ffmpeg_loaded(void) {
  pthread_mutex_lock(&g_loader_lock);
  if (g_ff.loaded) {
    int ok = (g_ff.loaded > 0);
    pthread_mutex_unlock(&g_loader_lock);
    return ok;
  }

  /* 1. Explicit env override (directory path or full dylib path) */
  const char* env = getenv("OFC_VDA_LIBAVCODEC");
  if (env && env[0]) {
    struct stat st;
    if (stat(env, &st) == 0 && S_ISDIR(st.st_mode)) {
      if (try_load_ffmpeg_from_dir(env)) {
        pthread_mutex_unlock(&g_loader_lock);
        return 1;
      }
    } else {
      char dir[1024];
      strncpy(dir, env, sizeof(dir) - 1);
      dir[sizeof(dir) - 1] = '\0';
      char* slash = strrchr(dir, '/');
      if (slash) {
        *slash = '\0';
        if (try_load_ffmpeg_from_dir(dir)) {
          pthread_mutex_unlock(&g_loader_lock);
          return 1;
        }
      } else if (try_load_ffmpeg_from_dir(env)) {
        pthread_mutex_unlock(&g_loader_lock);
        return 1;
      }
    }
  }

  /* 2. System-wide staging location */
  if (try_load_ffmpeg_from_dir("/usr/local/ofc/lib")) {
    g_ff.loaded = 1;
    pthread_mutex_unlock(&g_loader_lock);
    return 1;
  }

  /* 3. Executable directory (@executable_path) */
  char exe_path[1024];
  uint32_t exe_sz = sizeof(exe_path);
  if (_NSGetExecutablePath(exe_path, &exe_sz) == 0) {
    char* slash = strrchr(exe_path, '/');
    if (slash) {
      *slash = '\0';
      if (try_load_ffmpeg_from_dir(exe_path)) {
        g_ff.loaded = 1;
        pthread_mutex_unlock(&g_loader_lock);
        return 1;
      }
    }
  }

  /* 4. Installed OFC-Net bundle fallback on 10.8.5-OFC1 */
  if (try_load_ffmpeg_from_dir("/Applications/OFC-Net.app/Contents/MacOS")) {
    g_ff.loaded = 1;
    pthread_mutex_unlock(&g_loader_lock);
    return 1;
  }

  g_ff.loaded = -1;
  pthread_mutex_unlock(&g_loader_lock);
  return 0;
}

static CFStringRef load_cfstring_const(void* h, const char* sym) {
  CFStringRef* p = (CFStringRef*)dlsym(h, sym);
  return p ? *p : NULL;
}

static void ensure_iosurface_loaded(void) {
  pthread_mutex_lock(&g_loader_lock);
  if (g_io.loaded) {
    pthread_mutex_unlock(&g_loader_lock);
    return;
  }
  g_io.loaded = -1;
  g_io.k_cv_iosurface_props = CFSTR("IOSurfaceProperties");

  void* cv = dlopen(
      "/System/Library/Frameworks/CoreVideo.framework/CoreVideo",
      RTLD_LAZY | RTLD_NOLOAD);
  if (!cv) {
    cv = dlopen(
        "/System/Library/Frameworks/CoreVideo.framework/CoreVideo",
        RTLD_LAZY | RTLD_LOCAL);
  }
  void* iof = dlopen(
      "/System/Library/Frameworks/IOSurface.framework/IOSurface",
      RTLD_LAZY | RTLD_LOCAL);
  if (cv && iof) {
    g_io.iosurface_fw = iof;
    g_io.cv_create_with_iosurface = dlsym(cv, "CVPixelBufferCreateWithIOSurface");
    g_io.cv_get_iosurface = dlsym(cv, "CVPixelBufferGetIOSurface");
    g_io.io_create = dlsym(iof, "IOSurfaceCreate");
    g_io.io_lock = dlsym(iof, "IOSurfaceLock");
    g_io.io_unlock = dlsym(iof, "IOSurfaceUnlock");
    g_io.io_get_base_addr = dlsym(iof, "IOSurfaceGetBaseAddress");
    g_io.io_get_bytes_per_row = dlsym(iof, "IOSurfaceGetBytesPerRow");
    g_io.k_width = load_cfstring_const(iof, "kIOSurfaceWidth");
    g_io.k_height = load_cfstring_const(iof, "kIOSurfaceHeight");
    g_io.k_bpe = load_cfstring_const(iof, "kIOSurfaceBytesPerElement");
    g_io.k_bpr = load_cfstring_const(iof, "kIOSurfaceBytesPerRow");
    g_io.k_pixfmt = load_cfstring_const(iof, "kIOSurfacePixelFormat");
    g_io.k_global = load_cfstring_const(iof, "kIOSurfaceIsGlobal");
    if (g_io.cv_create_with_iosurface && g_io.io_create && g_io.io_lock &&
        g_io.io_unlock && g_io.io_get_base_addr && g_io.io_get_bytes_per_row &&
        g_io.k_width && g_io.k_height && g_io.k_bpe && g_io.k_bpr &&
        g_io.k_pixfmt && g_io.k_global) {
      g_io.loaded = 1;
    }
  }
  pthread_mutex_unlock(&g_loader_lock);
}

/* Fast YUV420P -> '2vuy' (Cb Y0 Cr Y1 packed UYVY 4:2:2) converter */
static void convert_yuv420p_to_2vuy(const AVFrame* frame,
                                    uint8_t* dst,
                                    size_t dst_stride,
                                    int out_w,
                                    int out_h) {
  int w = frame->width < out_w ? frame->width : out_w;
  int h = frame->height < out_h ? frame->height : out_h;
  int even_w = w & ~1;

  for (int y = 0; y < h; y++) {
    const uint8_t* yp = frame->data[0] + y * frame->linesize[0];
    const uint8_t* up = frame->data[1] + (y >> 1) * frame->linesize[1];
    const uint8_t* vp = frame->data[2] + (y >> 1) * frame->linesize[2];
    uint8_t* dp = dst + y * dst_stride;
    int x = 0;

#ifdef __ALTIVEC__
    /* Process 16 luma pixels -> 32 UYVY bytes per iteration */
    for (; x + 16 <= even_w; x += 16) {
      /* Unaligned safe loads via vec_perm/vec_lvsl on PPC32 */
      vector unsigned char y_lo = vec_ld(0, yp + x);
      vector unsigned char y_hi = vec_ld(15, yp + x);
      vector unsigned char y_perm = vec_lvsl(0, yp + x);
      vector unsigned char yv = vec_perm(y_lo, y_hi, y_perm);

      vector unsigned char u_lo = vec_ld(0, up + (x >> 1));
      vector unsigned char u_hi = vec_ld(7, up + (x >> 1));
      vector unsigned char u_perm = vec_lvsl(0, up + (x >> 1));
      vector unsigned char uv = vec_perm(u_lo, u_hi, u_perm);

      vector unsigned char v_lo = vec_ld(0, vp + (x >> 1));
      vector unsigned char v_hi = vec_ld(7, vp + (x >> 1));
      vector unsigned char v_perm = vec_lvsl(0, vp + (x >> 1));
      vector unsigned char vv = vec_perm(v_lo, v_hi, v_perm);

      /* uv[0..7], vv[0..7] -> chroma[0..15] = {U0,V0,U1,V1,...,U7,V7} */
      vector unsigned char chroma = vec_mergeh(uv, vv);
      /* chroma[0..7] with yv[0..7] -> {U0,Y0,V0,Y1,U1,Y2,V1,Y3,...} */
      vector unsigned char out0 = vec_mergeh(chroma, yv);
      /* chroma[8..15] with yv[8..15] -> next 8 pixels */
      vector unsigned char out1 = vec_mergel(chroma, yv);

      /* dst is 16-byte aligned for IOSurface & CVPixelBuffer rows */
      if ((((uintptr_t)(dp + x * 2)) & 15) == 0) {
        vec_st(out0, 0, dp + x * 2);
        vec_st(out1, 16, dp + x * 2);
      } else {
        uint8_t tmp[32] __attribute__((aligned(16)));
        vec_st(out0, 0, tmp);
        vec_st(out1, 16, tmp);
        memcpy(dp + x * 2, tmp, 32);
      }
    }
#endif

    for (; x < even_w; x += 2) {
      int cx = x >> 1;
      dp[x * 2 + 0] = up[cx];
      dp[x * 2 + 1] = yp[x];
      dp[x * 2 + 2] = vp[cx];
      dp[x * 2 + 3] = yp[x + 1];
    }
    if (w & 1) {
      int cx = (w - 1) >> 1;
      dp[(w - 1) * 2 + 0] = up[cx];
      dp[(w - 1) * 2 + 1] = yp[w - 1];
    }
  }
}

/* Fast YUV420P -> NV12 ('420v'/'420f') bi-planar converter */
static void convert_yuv420p_to_nv12(const AVFrame* frame,
                                    uint8_t* y_dst, size_t y_stride,
                                    uint8_t* uv_dst, size_t uv_stride,
                                    int out_w, int out_h) {
  int w = frame->width < out_w ? frame->width : out_w;
  int h = frame->height < out_h ? frame->height : out_h;
  for (int y = 0; y < h; y++) {
    memcpy(y_dst + y * y_stride, frame->data[0] + y * frame->linesize[0], (size_t)w);
  }
  int cw = (w + 1) >> 1;
  int ch = (h + 1) >> 1;
  for (int y = 0; y < ch; y++) {
    const uint8_t* up = frame->data[1] + y * frame->linesize[1];
    const uint8_t* vp = frame->data[2] + y * frame->linesize[2];
    uint8_t* dp = uv_dst + y * uv_stride;
    int x = 0;
#ifdef __ALTIVEC__
    for (; x + 16 <= cw; x += 16) {
      vector unsigned char u_lo = vec_ld(0, up + x);
      vector unsigned char u_hi = vec_ld(15, up + x);
      vector unsigned char uv = vec_perm(u_lo, u_hi, vec_lvsl(0, up + x));
      vector unsigned char v_lo = vec_ld(0, vp + x);
      vector unsigned char v_hi = vec_ld(15, vp + x);
      vector unsigned char vv = vec_perm(v_lo, v_hi, vec_lvsl(0, vp + x));
      vector unsigned char out0 = vec_mergeh(uv, vv);
      vector unsigned char out1 = vec_mergel(uv, vv);
      if ((((uintptr_t)(dp + x * 2)) & 15) == 0) {
        vec_st(out0, 0, dp + x * 2);
        vec_st(out1, 16, dp + x * 2);
      } else {
        uint8_t tmp[32] __attribute__((aligned(16)));
        vec_st(out0, 0, tmp);
        vec_st(out1, 16, tmp);
        memcpy(dp + x * 2, tmp, 32);
      }
    }
#endif
    for (; x < cw; x++) {
      dp[x * 2 + 0] = up[x];
      dp[x * 2 + 1] = vp[x];
    }
  }
}

typedef struct {
  int in_use;
  int dont_emit;
  int64_t seq;
  CFDictionaryRef frame_info; /* retained */
} FrameInfoSlot;

struct OpaqueVDADecoder {
  pthread_mutex_t lock;
  AVCodecContext* ctx;
  AVPacket* pkt;
  AVFrame* frame;
  uint8_t* pkt_buf;
  size_t pkt_buf_cap;

  int width;
  int height;
  OSType pixel_format;
  int want_iosurface;

  VDADecoderOutputCallbackFn callback;
  void* refcon;

  int64_t next_seq;
  FrameInfoSlot slots[VDA_FRAMEINFO_SLOTS];
};

static void slot_store(struct OpaqueVDADecoder* dec, int64_t seq,
                       CFDictionaryRef fi, int dont_emit) {
  int idx = -1;
  for (int i = 0; i < VDA_FRAMEINFO_SLOTS; i++) {
    if (!dec->slots[i].in_use) {
      idx = i;
      break;
    }
  }
  if (idx < 0) {
    /* Evict oldest slot defensively and balance caller callback/refcount */
    int oldest = 0;
    for (int i = 1; i < VDA_FRAMEINFO_SLOTS; i++) {
      if (dec->slots[i].seq < dec->slots[oldest].seq) oldest = i;
    }
    CFDictionaryRef evicted = dec->slots[oldest].frame_info;
    dec->slots[oldest].frame_info = NULL;
    dec->slots[oldest].in_use = 0;
    if (dec->callback) {
      dec->callback(dec->refcon, evicted, kVDADecoderNoErr,
                    kVDADecodeInfo_FrameDropped, NULL);
    }
    if (evicted) {
      CFRelease(evicted);
    }
    idx = oldest;
  }
  dec->slots[idx].in_use = 1;
  dec->slots[idx].dont_emit = dont_emit;
  dec->slots[idx].seq = seq;
  dec->slots[idx].frame_info = fi ? (CFDictionaryRef)CFRetain(fi) : NULL;
}

static int slot_take(struct OpaqueVDADecoder* dec, int64_t seq,
                     CFDictionaryRef* out_fi, int* out_dont_emit) {
  for (int i = 0; i < VDA_FRAMEINFO_SLOTS; i++) {
    if (dec->slots[i].in_use && dec->slots[i].seq == seq) {
      *out_fi = dec->slots[i].frame_info;
      if (out_dont_emit) *out_dont_emit = dec->slots[i].dont_emit;
      dec->slots[i].frame_info = NULL;
      dec->slots[i].dont_emit = 0;
      dec->slots[i].in_use = 0;
      return 1;
    }
  }
  *out_fi = NULL;
  if (out_dont_emit) *out_dont_emit = 0;
  return 0;
}

static void slot_drain_all(struct OpaqueVDADecoder* dec, int invoke_callback) {
  for (int i = 0; i < VDA_FRAMEINFO_SLOTS; i++) {
    if (dec->slots[i].in_use) {
      CFDictionaryRef fi = dec->slots[i].frame_info;
      dec->slots[i].frame_info = NULL;
      dec->slots[i].in_use = 0;
      if (invoke_callback && dec->callback) {
        dec->callback(dec->refcon, fi, kVDADecoderNoErr,
                      kVDADecodeInfo_FrameDropped, NULL);
      }
      if (fi) CFRelease(fi);
    }
  }
}

static CVPixelBufferRef make_pixel_buffer(struct OpaqueVDADecoder* dec,
                                          const AVFrame* frame) {
  int w = frame->width > 0 ? frame->width : dec->width;
  int h = frame->height > 0 ? frame->height : dec->height;
  CVPixelBufferRef pb = NULL;

  if (dec->pixel_format == kCVPixelFormatType_422YpCbCr8) {
    /* Try IOSurface-backed CVPixelBuffer when requested & available */
    if (dec->want_iosurface && g_io.loaded > 0) {
      int32_t iw = w;
      int32_t ih = h;
      int32_t bpe = 2;
      int32_t bpr = (w * 2 + 15) & ~15;
      int32_t pf = (int32_t)kCVPixelFormatType_422YpCbCr8;

      CFNumberRef nw = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &iw);
      CFNumberRef nh = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &ih);
      CFNumberRef nbpe = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &bpe);
      CFNumberRef nbpr = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &bpr);
      CFNumberRef npf = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &pf);

      const void* keys[] = {g_io.k_width, g_io.k_height, g_io.k_bpe,
                            g_io.k_bpr, g_io.k_pixfmt, g_io.k_global};
      const void* vals[] = {nw, nh, nbpe, nbpr, npf, kCFBooleanTrue};
      CFDictionaryRef props = CFDictionaryCreate(
          kCFAllocatorDefault, keys, vals, 6,
          &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);

      IOSurfaceRefCompat surf = g_io.io_create(props);
      CFRelease(props);
      CFRelease(nw); CFRelease(nh); CFRelease(nbpe);
      CFRelease(nbpr); CFRelease(npf);

      if (surf) {
        uint32_t seed = 0;
        if (g_io.io_lock(surf, 0, &seed) == 0) {
          uint8_t* base = (uint8_t*)g_io.io_get_base_addr(surf);
          size_t stride = g_io.io_get_bytes_per_row(surf);
          int copied = 0;
          if (base && stride >= (size_t)w * 2) {
            convert_yuv420p_to_2vuy(frame, base, stride, w, h);
            copied = 1;
          }
          g_io.io_unlock(surf, 0, &seed);
          if (!copied ||
              g_io.cv_create_with_iosurface(kCFAllocatorDefault, surf,
                                            NULL, &pb) != kCVReturnSuccess) {
            pb = NULL;
          }
        }
        CFRelease(surf);
        if (pb) return pb;
      }
    }

    /* Fallback: standard CVPixelBufferCreate ('2vuy') */
    if (CVPixelBufferCreate(kCFAllocatorDefault, (size_t)w, (size_t)h,
                            kCVPixelFormatType_422YpCbCr8, NULL, &pb) != kCVReturnSuccess) {
      return NULL;
    }
    if (CVPixelBufferLockBaseAddress(pb, 0) != kCVReturnSuccess) {
      CVPixelBufferRelease(pb);
      return NULL;
    }
    uint8_t* base = (uint8_t*)CVPixelBufferGetBaseAddress(pb);
    size_t stride = CVPixelBufferGetBytesPerRow(pb);
    int ok = (base != NULL && stride >= (size_t)w * 2);
    if (ok) {
      convert_yuv420p_to_2vuy(frame, base, stride, w, h);
    }
    CVPixelBufferUnlockBaseAddress(pb, 0);
    if (!ok) {
      CVPixelBufferRelease(pb);
      return NULL;
    }
    return pb;
  }

  /* NV12 ('420v' or '420f') bi-planar path */
  if (CVPixelBufferCreate(kCFAllocatorDefault, (size_t)w, (size_t)h,
                          dec->pixel_format, NULL, &pb) != kCVReturnSuccess) {
    return NULL;
  }
  if (CVPixelBufferLockBaseAddress(pb, 0) != kCVReturnSuccess) {
    CVPixelBufferRelease(pb);
    return NULL;
  }
  uint8_t* y_dst = (uint8_t*)CVPixelBufferGetBaseAddressOfPlane(pb, 0);
  size_t y_stride = CVPixelBufferGetBytesPerRowOfPlane(pb, 0);
  uint8_t* uv_dst = (uint8_t*)CVPixelBufferGetBaseAddressOfPlane(pb, 1);
  size_t uv_stride = CVPixelBufferGetBytesPerRowOfPlane(pb, 1);
  int ok = (y_dst && uv_dst && y_stride >= (size_t)w &&
            uv_stride >= (size_t)(((w + 1) >> 1) * 2));
  if (ok) {
    convert_yuv420p_to_nv12(frame, y_dst, y_stride, uv_dst, uv_stride, w, h);
  }
  CVPixelBufferUnlockBaseAddress(pb, 0);
  if (!ok) {
    CVPixelBufferRelease(pb);
    return NULL;
  }
  return pb;
}

static void drain_frames(struct OpaqueVDADecoder* dec, int emit_frames) {
  for (;;) {
    int r = g_ff.avcodec_receive_frame(dec->ctx, dec->frame);
    if (r == VDA_AVERROR_EAGAIN || r == VDA_AVERROR_EOF) {
      break;
    }
    if (r < 0) {
      break;
    }
    CFDictionaryRef fi = NULL;
    int dont_emit = 0;
    (void)slot_take(dec, dec->frame->pts, &fi, &dont_emit);

    if (emit_frames && !dont_emit && dec->callback &&
        (dec->frame->format == VDA_AV_PIX_FMT_YUV420P ||
         dec->frame->format == VDA_AV_PIX_FMT_YUVJ420P)) {
      CVPixelBufferRef pb = make_pixel_buffer(dec, dec->frame);
      if (pb) {
        dec->callback(dec->refcon, fi, kVDADecoderNoErr, 0, pb);
        CVPixelBufferRelease(pb);
      } else {
        dec->callback(dec->refcon, fi, kVDADecoderDecoderFailedErr,
                      kVDADecodeInfo_FrameDropped, NULL);
      }
    } else if (dec->callback) {
      dec->callback(dec->refcon, fi, kVDADecoderNoErr,
                    kVDADecodeInfo_FrameDropped, NULL);
    }
    if (fi) CFRelease(fi);
    g_ff.av_frame_unref(dec->frame);
  }
}

static OSType pick_pixel_format(CFDictionaryRef attrs, int* out_want_iosurface) {
  *out_want_iosurface = 1; /* TN2267 default when attrs == NULL */
  if (!attrs) {
    return kCVPixelFormatType_422YpCbCr8;
  }
  *out_want_iosurface =
      (CFDictionaryGetValue(attrs, CFSTR("IOSurfaceProperties")) != NULL);

  CFTypeRef pf_val = CFDictionaryGetValue(attrs, kCVPixelBufferPixelFormatTypeKey);
  if (!pf_val) {
    return kCVPixelFormatType_422YpCbCr8;
  }
  if (CFGetTypeID(pf_val) == CFNumberGetTypeID()) {
    int32_t pf = 0;
    if (CFNumberGetValue((CFNumberRef)pf_val, kCFNumberSInt32Type, &pf)) {
      if ((OSType)pf == kCVPixelFormatType_422YpCbCr8 ||
          (OSType)pf == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange ||
          (OSType)pf == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange) {
        return (OSType)pf;
      }
    }
  } else if (CFGetTypeID(pf_val) == CFArrayGetTypeID()) {
    CFArrayRef arr = (CFArrayRef)pf_val;
    CFIndex n = CFArrayGetCount(arr);
    for (CFIndex i = 0; i < n; i++) {
      CFTypeRef item = CFArrayGetValueAtIndex(arr, i);
      if (item && CFGetTypeID(item) == CFNumberGetTypeID()) {
        int32_t pf = 0;
        if (CFNumberGetValue((CFNumberRef)item, kCFNumberSInt32Type, &pf)) {
          if ((OSType)pf == kCVPixelFormatType_422YpCbCr8 ||
              (OSType)pf == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange ||
              (OSType)pf == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange) {
            return (OSType)pf;
          }
        }
      }
    }
  }
  return kCVPixelFormatType_422YpCbCr8;
}

__attribute__((visibility("default")))
OSStatus VDADecoderCreate(CFDictionaryRef decoderConfiguration,
                          CFDictionaryRef destinationImageBufferAttributes,
                          VDADecoderOutputCallbackFn* outputCallback,
                          void* decoderOutputCallbackRefcon,
                          VDADecoder* decoderOut) {
  if (!decoderConfiguration || !outputCallback || !decoderOut) {
    return paramErr;
  }
  *decoderOut = NULL;

  /* Format check */
  CFNumberRef fmt_ref = (CFNumberRef)CFDictionaryGetValue(
      decoderConfiguration, kVDADecoderConfiguration_SourceFormat);
  if (!fmt_ref || CFGetTypeID(fmt_ref) != CFNumberGetTypeID()) {
    return kVDADecoderFormatNotSupportedErr;
  }
  int32_t fmt = 0;
  if (!CFNumberGetValue(fmt_ref, kCFNumberSInt32Type, &fmt) ||
      (OSType)fmt != VDA_FOURCC_AVC1) {
    return kVDADecoderFormatNotSupportedErr;
  }

  /* Required width, height, avcC */
  CFNumberRef w_ref = (CFNumberRef)CFDictionaryGetValue(
      decoderConfiguration, kVDADecoderConfiguration_Width);
  CFNumberRef h_ref = (CFNumberRef)CFDictionaryGetValue(
      decoderConfiguration, kVDADecoderConfiguration_Height);
  CFDataRef avcc_ref = (CFDataRef)CFDictionaryGetValue(
      decoderConfiguration, kVDADecoderConfiguration_avcCData);
  if (!w_ref || !h_ref || !avcc_ref ||
      CFGetTypeID(w_ref) != CFNumberGetTypeID() ||
      CFGetTypeID(h_ref) != CFNumberGetTypeID() ||
      CFGetTypeID(avcc_ref) != CFDataGetTypeID()) {
    return kVDADecoderConfigurationError;
  }

  int32_t width = 0, height = 0;
  if (!CFNumberGetValue(w_ref, kCFNumberSInt32Type, &width) ||
      !CFNumberGetValue(h_ref, kCFNumberSInt32Type, &height) ||
      width <= 0 || height <= 0) {
    return kVDADecoderConfigurationError;
  }

  CFIndex avcc_len = CFDataGetLength(avcc_ref);
  const uint8_t* avcc_ptr = CFDataGetBytePtr(avcc_ref);
  if (!avcc_ptr || avcc_len < 7) {
    return kVDADecoderConfigurationError;
  }

  if (!ensure_ffmpeg_loaded()) {
    return kVDADecoderHardwareNotSupportedErr;
  }
  ensure_iosurface_loaded();

  const AVCodec* codec = g_ff.avcodec_find_decoder((enum AVCodecID)VDA_AV_CODEC_ID_H264);
  if (!codec) {
    return kVDADecoderHardwareNotSupportedErr;
  }

  struct OpaqueVDADecoder* dec =
      (struct OpaqueVDADecoder*)calloc(1, sizeof(struct OpaqueVDADecoder));
  if (!dec) {
    return memFullErr;
  }
  pthread_mutex_init(&dec->lock, NULL);
  dec->width = width;
  dec->height = height;
  dec->pixel_format = pick_pixel_format(destinationImageBufferAttributes,
                                        &dec->want_iosurface);
  /* AppleVDADecoder passes (VDADecoderOutputCallback*)fn directly (TN2267) */
  dec->callback = (VDADecoderOutputCallbackFn)outputCallback;
  dec->refcon = decoderOutputCallbackRefcon;
  dec->next_seq = 1;

  dec->ctx = g_ff.avcodec_alloc_context3(codec);
  dec->pkt = g_ff.av_packet_alloc();
  dec->frame = g_ff.av_frame_alloc();
  if (!dec->ctx || !dec->pkt || !dec->frame) {
    if (dec->ctx) g_ff.avcodec_free_context(&dec->ctx);
    if (dec->pkt) g_ff.av_packet_free(&dec->pkt);
    if (dec->frame) g_ff.av_frame_free(&dec->frame);
    pthread_mutex_destroy(&dec->lock);
    free(dec);
    return memFullErr;
  }

  dec->ctx->width = width;
  dec->ctx->height = height;
  dec->ctx->extradata_size = (int)avcc_len;
  dec->ctx->extradata =
      (uint8_t*)g_ff.av_malloc((size_t)avcc_len + VDA_AV_INPUT_BUFFER_PADDING_SIZE);
  if (!dec->ctx->extradata) {
    g_ff.avcodec_free_context(&dec->ctx);
    g_ff.av_packet_free(&dec->pkt);
    g_ff.av_frame_free(&dec->frame);
    pthread_mutex_destroy(&dec->lock);
    free(dec);
    return memFullErr;
  }
  memcpy(dec->ctx->extradata, avcc_ptr, (size_t)avcc_len);
  memset(dec->ctx->extradata + avcc_len, 0, VDA_AV_INPUT_BUFFER_PADDING_SIZE);

  /* Dual-core G5 sweet spot; allow override via env */
  int threads = 2;
  const char* tenv = getenv("OFC_VDA_THREADS");
  if (tenv && tenv[0]) {
    int parsed = atoi(tenv);
    if (parsed >= 1 && parsed <= 8) threads = parsed;
  }
  dec->ctx->thread_count = threads;
  dec->ctx->thread_type = FF_THREAD_FRAME | FF_THREAD_SLICE;

  if (g_ff.avcodec_open2(dec->ctx, codec, NULL) < 0) {
    g_ff.avcodec_free_context(&dec->ctx);
    g_ff.av_packet_free(&dec->pkt);
    g_ff.av_frame_free(&dec->frame);
    pthread_mutex_destroy(&dec->lock);
    free(dec);
    return kVDADecoderConfigurationError;
  }

  *decoderOut = dec;
  return kVDADecoderNoErr;
}

__attribute__((visibility("default")))
OSStatus VDADecoderDecode(VDADecoder decoder,
                          uint32_t decodeFlags,
                          CFTypeRef compressedBuffer,
                          CFDictionaryRef frameInfo) {
  if (!decoder || !compressedBuffer || !decoder->ctx) {
    return paramErr;
  }
  if (CFGetTypeID(compressedBuffer) != CFDataGetTypeID()) {
    return paramErr;
  }
  CFDataRef data = (CFDataRef)compressedBuffer;
  CFIndex len = CFDataGetLength(data);
  const uint8_t* ptr = CFDataGetBytePtr(data);
  if (!ptr || len <= 0 || len > (CFIndex)(INT_MAX - VDA_AV_INPUT_BUFFER_PADDING_SIZE)) {
    return paramErr;
  }

  int dont_emit = (decodeFlags & kVDADecoderDecodeFlags_DontEmitFrame) != 0;

  pthread_mutex_lock(&decoder->lock);

  size_t need = (size_t)len + VDA_AV_INPUT_BUFFER_PADDING_SIZE;
  if (need > decoder->pkt_buf_cap) {
    uint8_t* nb = (uint8_t*)realloc(decoder->pkt_buf, need);
    if (!nb) {
      pthread_mutex_unlock(&decoder->lock);
      return memFullErr;
    }
    decoder->pkt_buf = nb;
    decoder->pkt_buf_cap = need;
  }
  memcpy(decoder->pkt_buf, ptr, (size_t)len);
  memset(decoder->pkt_buf + len, 0, VDA_AV_INPUT_BUFFER_PADDING_SIZE);

  int64_t seq = decoder->next_seq++;
  slot_store(decoder, seq, frameInfo, dont_emit);

  g_ff.av_packet_unref(decoder->pkt);
  decoder->pkt->data = decoder->pkt_buf;
  decoder->pkt->size = (int)len;
  decoder->pkt->pts = seq;
  decoder->pkt->dts = seq;

  int send_ret = g_ff.avcodec_send_packet(decoder->ctx, decoder->pkt);
  if (send_ret == VDA_AVERROR_EAGAIN) {
    drain_frames(decoder, 1);
    send_ret = g_ff.avcodec_send_packet(decoder->ctx, decoder->pkt);
  }
  if (send_ret < 0) {
    /* Drop unmatched slot and notify failure */
    CFDictionaryRef fi = NULL;
    (void)slot_take(decoder, seq, &fi, NULL);
    if (fi) CFRelease(fi);
    pthread_mutex_unlock(&decoder->lock);
    return kVDADecoderDecoderFailedErr;
  }

  drain_frames(decoder, 1);
  pthread_mutex_unlock(&decoder->lock);
  return kVDADecoderNoErr;
}

__attribute__((visibility("default")))
OSStatus VDADecoderFlush(VDADecoder decoder, uint32_t flushFlags) {
  if (!decoder || !decoder->ctx) {
    return paramErr;
  }
  int emit = (flushFlags & kVDADecoderFlush_EmitFrames) != 0;
  pthread_mutex_lock(&decoder->lock);
  if (emit) {
    /* Send EOF drain packet so FFmpeg emits buffered DPB frames */
    (void)g_ff.avcodec_send_packet(decoder->ctx, NULL);
    drain_frames(decoder, 1);
  }
  /* Invoke callback with FrameDropped/NULL for any remaining queued slots
   * (matches Apple x86_64 VDA Flush(0) contract without decoding DPB). */
  slot_drain_all(decoder, 1);
  g_ff.avcodec_flush_buffers(decoder->ctx);
  pthread_mutex_unlock(&decoder->lock);
  return kVDADecoderNoErr;
}

__attribute__((visibility("default")))
OSStatus VDADecoderDestroy(VDADecoder decoder) {
  if (!decoder) {
    return paramErr;
  }
  pthread_mutex_lock(&decoder->lock);
  slot_drain_all(decoder, 0);
  if (decoder->ctx) {
    g_ff.avcodec_free_context(&decoder->ctx);
  }
  if (decoder->pkt) {
    g_ff.av_packet_free(&decoder->pkt);
  }
  if (decoder->frame) {
    g_ff.av_frame_free(&decoder->frame);
  }
  free(decoder->pkt_buf);
  decoder->pkt_buf = NULL;
  pthread_mutex_unlock(&decoder->lock);
  pthread_mutex_destroy(&decoder->lock);
  free(decoder);
  return kVDADecoderNoErr;
}
