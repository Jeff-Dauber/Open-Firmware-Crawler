/*
 * ofc_vidplay.m — Standalone PPC32 AltiVec external video player for OFC-Net Wave 16.
 *
 * Isolates YouTube / MP4 / MKV / WebM demuxing, decoding, A/V sync, and rendering
 * completely OUTSIDE the OFC-Net browser process:
 *   - Links against existing /Applications/OFC-Net.app/Contents/MacOS/libav{format,codec,util}
 *   - Supports local file paths OR "-" (stdin pipe via custom AVIOContext)
 *   - Fast integer YUV420P -> BGRA software blit via CoreGraphics (zero NV43 GL thrash)
 *   - Smooth stereo S16 AudioQueue output (FLTP / S16P / FLT / S16 decoder output formats)
 *   - Dedicated demux + video-decode + audio-decode threads with bounded queues
 *
 * Controls: Space = pause/resume, Q / Esc = quit.
 */

#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#import <AudioToolbox/AudioToolbox.h>
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/avutil.h>
#include <libavutil/imgutils.h>
#include <libavutil/time.h>

#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/time.h>
#include <mach/mach.h>
#include <mach/thread_policy.h>

#define MAX_VPKTS 120
#define MAX_APKTS 240
#define AQ_NUM_BUFS 3
#define AQ_BUF_FRAMES 1024
#define AVIO_BUF_SZ 65536

/* ---------- Thread-safe AVPacket FIFO ---------- */
typedef struct PktNode {
    AVPacket *pkt;
    struct PktNode *next;
} PktNode;

typedef struct {
    PktNode *head, *tail;
    int count;
    int max_count;
    int abort_flag;
    int eof_flag;
    pthread_mutex_t mu;
    pthread_cond_t not_empty;
    pthread_cond_t not_full;
} PktQueue;

static void pq_init(PktQueue *q, int max_count) {
    memset(q, 0, sizeof(*q));
    q->max_count = max_count;
    pthread_mutex_init(&q->mu, NULL);
    pthread_cond_init(&q->not_empty, NULL);
    pthread_cond_init(&q->not_full, NULL);
}

static void pq_abort(PktQueue *q) {
    pthread_mutex_lock(&q->mu);
    q->abort_flag = 1;
    pthread_cond_broadcast(&q->not_empty);
    pthread_cond_broadcast(&q->not_full);
    pthread_mutex_unlock(&q->mu);
}

static void pq_eof(PktQueue *q) {
    pthread_mutex_lock(&q->mu);
    q->eof_flag = 1;
    pthread_cond_broadcast(&q->not_empty);
    pthread_mutex_unlock(&q->mu);
}

static int pq_push(PktQueue *q, AVPacket *pkt) {
    pthread_mutex_lock(&q->mu);
    while (q->count >= q->max_count && !q->abort_flag) {
        pthread_cond_wait(&q->not_full, &q->mu);
    }
    if (q->abort_flag) {
        pthread_mutex_unlock(&q->mu);
        return -1;
    }
    PktNode *n = (PktNode *)malloc(sizeof(PktNode));
    n->pkt = pkt;
    n->next = NULL;
    if (q->tail) q->tail->next = n;
    else q->head = n;
    q->tail = n;
    q->count++;
    pthread_cond_signal(&q->not_empty);
    pthread_mutex_unlock(&q->mu);
    return 0;
}

static AVPacket *pq_pop(PktQueue *q) {
    pthread_mutex_lock(&q->mu);
    while (!q->head && !q->abort_flag && !q->eof_flag) {
        pthread_cond_wait(&q->not_empty, &q->mu);
    }
    if (q->abort_flag || !q->head) {
        pthread_mutex_unlock(&q->mu);
        return NULL;
    }
    PktNode *n = q->head;
    q->head = n->next;
    if (!q->head) q->tail = NULL;
    q->count--;
    AVPacket *pkt = n->pkt;
    free(n);
    pthread_cond_signal(&q->not_full);
    pthread_mutex_unlock(&q->mu);
    return pkt;
}

static void pq_clear(PktQueue *q) {
    pthread_mutex_lock(&q->mu);
    PktNode *n = q->head;
    while (n) {
        PktNode *nx = n->next;
        av_packet_free(&n->pkt);
        free(n);
        n = nx;
    }
    q->head = q->tail = NULL;
    q->count = 0;
    pthread_mutex_unlock(&q->mu);
}

/* ---------- Lock-free atomic SPSC ring buffer for decoded S16 stereo PCM ---------- */
#define PCM_RING_SAMPLES (1u << 18) /* 262144 samples = ~2.73 sec stereo @ 48 kHz (power of 2) */
#define PCM_RING_MASK    (PCM_RING_SAMPLES - 1u)
typedef struct {
    int16_t buf[PCM_RING_SAMPLES];
    uint32_t rpos;      /* consumer-owned (aq_callback) */
    uint32_t wpos;      /* producer-owned (audio_thread) */
    int abort_flag;
} PcmRing;

static void ring_init(PcmRing *r) {
    memset(r, 0, sizeof(*r));
}

static void ring_abort(PcmRing *r) {
    __atomic_store_n(&r->abort_flag, 1, __ATOMIC_RELEASE);
}

static uint32_t ring_used(const PcmRing *r) {
    /* Load rpos before wpos so consumer advance cannot cause unsigned underflow. */
    uint32_t rp = __atomic_load_n(&r->rpos, __ATOMIC_ACQUIRE);
    uint32_t wp = __atomic_load_n(&r->wpos, __ATOMIC_ACQUIRE);
    uint32_t used = wp - rp;
    if ((int32_t)used < 0) return 0u;
    return (used > PCM_RING_SAMPLES) ? PCM_RING_SAMPLES : used;
}

static void ring_write(PcmRing *r, const int16_t *data, size_t nsamples) {
    size_t written = 0;
    while (written < nsamples && !__atomic_load_n(&r->abort_flag, __ATOMIC_ACQUIRE)) {
        uint32_t wp = __atomic_load_n(&r->wpos, __ATOMIC_RELAXED);
        uint32_t rp = __atomic_load_n(&r->rpos, __ATOMIC_ACQUIRE);
        uint32_t used = wp - rp;
        uint32_t avail = (used < PCM_RING_SAMPLES) ? (PCM_RING_SAMPLES - used) : 0u;
        if (avail == 0u) {
            usleep(2000);
            continue;
        }
        uint32_t idx = wp & PCM_RING_MASK;
        size_t chunk = nsamples - written;
        if (chunk > (size_t)avail) chunk = (size_t)avail;
        size_t to_end = PCM_RING_SAMPLES - idx;
        if (chunk > to_end) chunk = to_end;
        memcpy(&r->buf[idx], data + written, chunk * sizeof(int16_t));
        wp += (uint32_t)chunk;
        __atomic_store_n(&r->wpos, wp, __ATOMIC_RELEASE);
        written += chunk;
    }
}

static size_t ring_read(PcmRing *r, int16_t *out, size_t nsamples) {
    uint32_t rp = __atomic_load_n(&r->rpos, __ATOMIC_RELAXED);
    uint32_t wp = __atomic_load_n(&r->wpos, __ATOMIC_ACQUIRE);
    uint32_t avail = wp - rp;
    if (avail > PCM_RING_SAMPLES) avail = PCM_RING_SAMPLES;
    size_t got = (nsamples < (size_t)avail) ? nsamples : (size_t)avail;
    size_t done = 0;
    while (done < got) {
        uint32_t idx = rp & PCM_RING_MASK;
        size_t to_end = PCM_RING_SAMPLES - idx;
        size_t chunk = got - done;
        if (chunk > to_end) chunk = to_end;
        memcpy(out + done, &r->buf[idx], chunk * sizeof(int16_t));
        rp += (uint32_t)chunk;
        done += chunk;
    }
    if (got > 0) {
        __atomic_store_n(&r->rpos, rp, __ATOMIC_RELEASE);
    }
    return got;
}

/* ---------- Player State ---------- */
typedef struct PlayerState {
    char input_path[2048];
    char title[512];
    int use_stdin;
    int max_width;
    int quit_flag;
    int paused;
    int auto_quit;
    int eof_all;

    AVFormatContext *fmt_ctx;
    AVIOContext *avio_ctx;
    uint8_t *avio_buf;

    int audio_fd;
    char audio_path[2048];
    AVFormatContext *a_fmt_ctx;
    AVIOContext *a_avio_ctx;
    uint8_t *a_avio_buf;
    int a_sep_idx;

    int v_idx, a_idx;
    AVCodecContext *v_ctx, *a_ctx;
    AVRational v_tb, a_tb;
    int vid_w, vid_h;
    int out_w, out_h;
    int sample_rate;
    int audio_ok;

    PktQueue vq, aq;
    PcmRing pcm_ring;

    /* AudioQueue */
    AudioQueueRef aq_ref;
    double audio_clock;      /* last decoded audio PTS (seconds) */
    double audio_clock_wall; /* wall time when audio_clock updated */
    double audio_base_pts;   /* first real decoded audio PTS */
    int audio_started_pts;   /* 1 once audio_base_pts is anchored */
    uint32_t aq_frames_played; /* atomic 32-bit counter written only by aq_callback */
    uint32_t aq_frames_last;   /* guarded by clk_mu for wrap-safe 64-bit accumulation */
    int64_t aq_frames_total;   /* guarded by clk_mu */
    double start_wall;
    pthread_mutex_t clk_mu;

    /* Shared latest RGB frame (triple-buffered so CGContextDrawImage runs outside fb_mu) */
    uint8_t *rgb_buf[3];
    int front_buf;
    int draw_buf;
    int rgb_w, rgb_h;
    int frame_ready;
    pthread_mutex_t fb_mu;

    /* Telemetry */
    volatile int frames_shown;
    volatile int frames_dropped;
    volatile int audio_pkts;
    volatile double last_vpts;

    pthread_t demux_th, admx_th, vdec_th, adec_th;
    int has_demux, has_admx, has_vdec, has_adec;

    void *view_obj; /* OFCVideoView* */
    void *win_obj;  /* NSWindow* */
} PlayerState;

static PlayerState g_ps;

static double now_sec(void) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (double)tv.tv_sec + (double)tv.tv_usec * 1e-6;
}

static double get_master_clock(PlayerState *ps) {
    pthread_mutex_lock(&ps->clk_mu);
    double clk;
    if (__atomic_load_n(&ps->paused, __ATOMIC_ACQUIRE)) {
        clk = ps->audio_clock;
    } else if (ps->audio_ok && ps->audio_started_pts && ps->sample_rate > 0) {
        /* True playout clock: subtract samples still buffered in pcm_ring + AudioQueue! */
        uint32_t cur_frames = __atomic_load_n(&ps->aq_frames_played, __ATOMIC_ACQUIRE);
        uint32_t delta = cur_frames - ps->aq_frames_last;
        ps->aq_frames_last = cur_frames;
        ps->aq_frames_total += (int64_t)delta;
        double aq_lat_sec = (double)(AQ_NUM_BUFS * AQ_BUF_FRAMES) / (double)ps->sample_rate;
        if (ps->aq_frames_total > 0) {
            clk = ps->audio_base_pts + ((double)ps->aq_frames_total / (double)ps->sample_rate) - aq_lat_sec;
        } else {
            double ring_sec = (double)ring_used(&ps->pcm_ring) / (2.0 * (double)ps->sample_rate);
            clk = ps->audio_clock - ring_sec - aq_lat_sec;
        }
        if (clk < 0.0) clk = 0.0;
    } else {
        clk = now_sec() - ps->start_wall;
    }
    pthread_mutex_unlock(&ps->clk_mu);
    return clk;
}

/* ---------- Custom stdin / file AVIO reader (FFmpeg built with --disable-network) ---------- */
static int stdin_read_packet(void *opaque, uint8_t *buf, int buf_size) {
    (void)opaque;
    ssize_t n;
    do {
        n = read(STDIN_FILENO, buf, (size_t)buf_size);
    } while (n < 0 && errno == EINTR);
    if (n <= 0) return AVERROR_EOF;
    return (int)n;
}

static int file_read_packet(void *opaque, uint8_t *buf, int buf_size) {
    FILE *fp = (FILE *)opaque;
    size_t n = fread(buf, 1, (size_t)buf_size, fp);
    if (n == 0) return AVERROR_EOF;
    return (int)n;
}

static int64_t file_seek_cb(void *opaque, int64_t offset, int whence) {
    FILE *fp = (FILE *)opaque;
    if (whence == AVSEEK_SIZE) {
        long cur = ftell(fp);
        fseek(fp, 0, SEEK_END);
        long sz = ftell(fp);
        fseek(fp, cur, SEEK_SET);
        return (int64_t)sz;
    }
    if (fseeko(fp, (off_t)offset, whence) != 0) return -1;
    return (int64_t)ftello(fp);
}

/* ---------- Fast integer YUV420P -> XRGB32/BGRX32 converter ---------- */
static inline uint8_t clamp_u8(int x) {
    if ((unsigned)x > 255u) return (x < 0) ? 0 : 255;
    return (uint8_t)x;
}

static void set_thread_affinity_tag(integer_t tag) {
    thread_affinity_policy_data_t pol = { tag };
    thread_port_t th = mach_thread_self();
    thread_policy_set(th, THREAD_AFFINITY_POLICY, (thread_policy_t)&pol, THREAD_AFFINITY_POLICY_COUNT);
    mach_port_deallocate(mach_task_self(), th);
}

static void yuv420p_to_bgra(const AVFrame *f, uint8_t *dst, int out_w, int out_h) {
    int src_w = f->width;
    int src_h = f->height;
    const uint8_t *Y = f->data[0];
    const uint8_t *U = f->data[1];
    const uint8_t *V = f->data[2];
    int sy = f->linesize[0], su = f->linesize[1], sv = f->linesize[2];

    if (out_w == src_w && out_h == src_h) {
        for (int y = 0; y < out_h; y++) {
            const uint8_t *py = Y + y * sy;
            const uint8_t *pu = U + (y >> 1) * su;
            const uint8_t *pv = V + (y >> 1) * sv;
            uint32_t *pd = (uint32_t *)(dst + y * out_w * 4);
            for (int x = 0; x < out_w; x += 2) {
                int u = (int)pu[x >> 1] - 128;
                int v = (int)pv[x >> 1] - 128;
                int r_off = (359 * v) >> 8;
                int g_off = (88 * u + 183 * v) >> 8;
                int b_off = (454 * u) >> 8;

                int y0 = (int)py[x];
                pd[x] = 0xFF000000u
                      | ((uint32_t)clamp_u8(y0 + r_off) << 16)
                      | ((uint32_t)clamp_u8(y0 - g_off) << 8)
                      |  (uint32_t)clamp_u8(y0 + b_off);

                if (x + 1 < out_w) {
                    int y1 = (int)py[x + 1];
                    pd[x + 1] = 0xFF000000u
                              | ((uint32_t)clamp_u8(y1 + r_off) << 16)
                              | ((uint32_t)clamp_u8(y1 - g_off) << 8)
                              |  (uint32_t)clamp_u8(y1 + b_off);
                }
            }
        }
        return;
    }

    /* Fast 16.16 fixed-point scaled conversion (zero 64-bit div in pixel loop!) */
    uint32_t x_step = (uint32_t)(((uint64_t)src_w << 16) / (uint32_t)out_w);
    uint32_t y_step = (uint32_t)(((uint64_t)src_h << 16) / (uint32_t)out_h);
    uint32_t yf = 0;
    for (int y = 0; y < out_h; y++, yf += y_step) {
        int src_y = (int)(yf >> 16);
        const uint8_t *py = Y + src_y * sy;
        const uint8_t *pu = U + (src_y >> 1) * su;
        const uint8_t *pv = V + (src_y >> 1) * sv;
        uint32_t *pd = (uint32_t *)(dst + y * out_w * 4);
        uint32_t xf = 0;
        int prev_cx = -1;
        int r_off = 0, g_off = 0, b_off = 0;
        for (int x = 0; x < out_w; x++, xf += x_step) {
            int sx = (int)(xf >> 16);
            int cx = sx >> 1;
            if (cx != prev_cx) {
                prev_cx = cx;
                int u = (int)pu[cx] - 128;
                int v = (int)pv[cx] - 128;
                r_off = (359 * v) >> 8;
                g_off = (88 * u + 183 * v) >> 8;
                b_off = (454 * u) >> 8;
            }
            int yv = (int)py[sx];
            pd[x] = 0xFF000000u
                  | ((uint32_t)clamp_u8(yv + r_off) << 16)
                  | ((uint32_t)clamp_u8(yv - g_off) << 8)
                  |  (uint32_t)clamp_u8(yv + b_off);
        }
    }
}

/* ---------- AudioQueue callback (strictly lock-free & wait-free) ---------- */
static void aq_callback(void *inUserData, AudioQueueRef inAQ, AudioQueueBufferRef inBuf) {
    PlayerState *ps = (PlayerState *)inUserData;
    int16_t *dst = (int16_t *)inBuf->mAudioData;
    size_t max_samples = inBuf->mAudioDataBytesCapacity / sizeof(int16_t);
    size_t got = 0;
    int paused = __atomic_load_n(&ps->paused, __ATOMIC_ACQUIRE);
    int quitting = __atomic_load_n(&ps->quit_flag, __ATOMIC_ACQUIRE);
    if (!paused && !quitting) {
        got = ring_read(&ps->pcm_ring, dst, max_samples);
        if (got > 0) {
            uint32_t played = __atomic_load_n(&ps->aq_frames_played, __ATOMIC_RELAXED);
            __atomic_store_n(&ps->aq_frames_played, played + (uint32_t)(got / 2), __ATOMIC_RELEASE);
        }
    }
    if (got < max_samples) {
        memset(dst + got, 0, (max_samples - got) * sizeof(int16_t));
    }
    inBuf->mAudioDataByteSize = (UInt32)(max_samples * sizeof(int16_t));
    if (!quitting) {
        AudioQueueEnqueueBuffer(inAQ, inBuf, 0, NULL);
    }
}

static int init_audio_queue(PlayerState *ps, int sample_rate) {
    AudioStreamBasicDescription fmt;
    memset(&fmt, 0, sizeof(fmt));
    fmt.mSampleRate = (sample_rate > 0) ? (Float64)sample_rate : 48000.0;
    fmt.mFormatID = kAudioFormatLinearPCM;
    fmt.mFormatFlags = kLinearPCMFormatFlagIsSignedInteger | kLinearPCMFormatFlagIsPacked;
#if __BIG_ENDIAN__
    fmt.mFormatFlags |= kLinearPCMFormatFlagIsBigEndian;
#endif
    fmt.mBitsPerChannel = 16;
    fmt.mChannelsPerFrame = 2;
    fmt.mFramesPerPacket = 1;
    fmt.mBytesPerFrame = 4;
    fmt.mBytesPerPacket = 4;

    OSStatus st = AudioQueueNewOutput(&fmt, aq_callback, ps, NULL, NULL, 0, &ps->aq_ref);
    if (st != noErr || !ps->aq_ref) {
        fprintf(stderr, "[OFC-VIDPLAY] WARN: AudioQueueNewOutput failed (%d), running video-only\n", (int)st);
        return -1;
    }
    UInt32 bsize = AQ_BUF_FRAMES * 4;
    for (int i = 0; i < AQ_NUM_BUFS; i++) {
        AudioQueueBufferRef abuf = NULL;
        st = AudioQueueAllocateBuffer(ps->aq_ref, bsize, &abuf);
        if (st != noErr || !abuf) {
            AudioQueueDispose(ps->aq_ref, true);
            ps->aq_ref = NULL;
            return -1;
        }
        memset(abuf->mAudioData, 0, bsize);
        abuf->mAudioDataByteSize = bsize;
        AudioQueueEnqueueBuffer(ps->aq_ref, abuf, 0, NULL);
    }
    AudioQueueStart(ps->aq_ref, NULL);
    return 0;
}

static inline int16_t float_to_s16(float x) {
    if (!(x == x)) return 0; /* NaN guard */
    if (x > 1.0f) x = 1.0f;
    else if (x < -1.0f) x = -1.0f;
    return (int16_t)(x * 32767.0f);
}

static void push_audio_frame(PlayerState *ps, AVFrame *f) {
    int ns = f->nb_samples;
    if (ns <= 0) return;
    int ch = f->ch_layout.nb_channels;
    if (ch <= 0) ch = 2;

    int16_t tmp_stack[4096 * 2];
    int16_t *tmp = (ns <= 4096) ? tmp_stack : (int16_t *)malloc((size_t)ns * 2 * sizeof(int16_t));
    if (!tmp) return;

    switch (f->format) {
        case AV_SAMPLE_FMT_FLTP: {
            const float *l = (const float *)f->data[0];
            const float *r = (ch > 1 && f->data[1]) ? (const float *)f->data[1] : l;
            for (int i = 0; i < ns; i++) {
                tmp[i * 2] = float_to_s16(l[i]);
                tmp[i * 2 + 1] = float_to_s16(r[i]);
            }
            break;
        }
        case AV_SAMPLE_FMT_S16P: {
            const int16_t *l = (const int16_t *)f->data[0];
            const int16_t *r = (ch > 1 && f->data[1]) ? (const int16_t *)f->data[1] : l;
            for (int i = 0; i < ns; i++) {
                tmp[i * 2] = l[i];
                tmp[i * 2 + 1] = r[i];
            }
            break;
        }
        case AV_SAMPLE_FMT_FLT: {
            const float *s = (const float *)f->data[0];
            for (int i = 0; i < ns; i++) {
                tmp[i * 2] = float_to_s16(s[i * ch]);
                tmp[i * 2 + 1] = float_to_s16((ch > 1) ? s[i * ch + 1] : s[i * ch]);
            }
            break;
        }
        case AV_SAMPLE_FMT_S16: {
            const int16_t *s = (const int16_t *)f->data[0];
            if (ch == 2) {
                memcpy(tmp, s, (size_t)ns * 2 * sizeof(int16_t));
            } else {
                for (int i = 0; i < ns; i++) {
                    tmp[i * 2] = s[i * ch];
                    tmp[i * 2 + 1] = (ch > 1) ? s[i * ch + 1] : s[i * ch];
                }
            }
            break;
        }
        default: {
            static int warned_fmt = -2;
            if (warned_fmt != f->format) {
                warned_fmt = f->format;
                const char *fname = av_get_sample_fmt_name((enum AVSampleFormat)f->format);
                fprintf(stderr, "[OFC-VIDPLAY] WARN: unsupported audio sample format %d (%s), outputting silence\n",
                        f->format, fname ? fname : "unknown");
                fflush(stderr);
            }
            memset(tmp, 0, (size_t)ns * 2 * sizeof(int16_t));
            break;
        }
    }

    ring_write(&ps->pcm_ring, tmp, (size_t)ns * 2);
    if (tmp != tmp_stack) free(tmp);
}

/* ---------- Cocoa View ---------- */
@interface OFCVideoView : NSView
@end

@implementation OFCVideoView
- (BOOL)acceptsFirstResponder { return YES; }

- (void)drawRect:(NSRect)dirtyRect {
    (void)dirtyRect;
    NSRect bounds = [self bounds];
    CGContextRef ctx = (CGContextRef)[[NSGraphicsContext currentContext] graphicsPort];
    if (!ctx) return;

    CGContextSetRGBFillColor(ctx, 0.03, 0.04, 0.06, 1.0);
    CGContextFillRect(ctx, NSRectToCGRect(bounds));

    CGImageRef img = NULL;
    int img_w = 0, img_h = 0;
    int pinned_idx = -1;

    pthread_mutex_lock(&g_ps.fb_mu);
    int idx = g_ps.front_buf;
    uint8_t *buf = (idx >= 0 && idx < 3) ? g_ps.rgb_buf[idx] : NULL;
    int w = g_ps.rgb_w;
    int h = g_ps.rgb_h;
    int ready = g_ps.frame_ready;
    if (buf && ready && w > 0 && h > 0) {
        CGDataProviderRef prov = CGDataProviderCreateWithData(NULL, buf, (size_t)w * (size_t)h * 4, NULL);
        CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        if (prov && cs) {
            img = CGImageCreate(
                (size_t)w, (size_t)h, 8, 32, (size_t)w * 4, cs,
                kCGBitmapByteOrder32Host | kCGImageAlphaNoneSkipFirst,
                prov, NULL, false, kCGRenderingIntentDefault
            );
            if (img) {
                CGImageRetain(img);
                g_ps.draw_buf = idx;
                pinned_idx = idx;
                img_w = w;
                img_h = h;
            }
        }
        if (cs) CGColorSpaceRelease(cs);
        if (prov) CGDataProviderRelease(prov);
    }
    pthread_mutex_unlock(&g_ps.fb_mu);

    if (img) {
        /* Blit completely outside fb_mu so video_thread never stalls on CoreGraphics. */
        float bw = (float)bounds.size.width;
        float bh = (float)bounds.size.height;
        if (bw > 0.0f && bh > 0.0f && img_w > 0 && img_h > 0) {
            float sa = (float)img_w / (float)img_h;
            float da = bw / bh;
            CGRect dst;
            if (da > sa) {
                float rw = bh * sa;
                dst = CGRectMake((bw - rw) * 0.5f, 0.0f, rw, bh);
            } else {
                float rh = bw / sa;
                dst = CGRectMake(0.0f, (bh - rh) * 0.5f, bw, rh);
            }
            CGContextSetInterpolationQuality(ctx, kCGInterpolationLow);
            CGContextDrawImage(ctx, dst, img);
        }
        CGImageRelease(img); /* release our snapshot retain */
        CGImageRelease(img); /* release CGImageCreate ownership */
    }

    if (pinned_idx >= 0) {
        pthread_mutex_lock(&g_ps.fb_mu);
        if (g_ps.draw_buf == pinned_idx) g_ps.draw_buf = -1;
        pthread_mutex_unlock(&g_ps.fb_mu);
    }
}

- (void)keyDown:(NSEvent *)event {
    NSString *chars = [event charactersIgnoringModifiers];
    if ([chars length] > 0) {
        unichar ch = [chars characterAtIndex:0];
        if (ch == ' ') {
            int new_paused;
            pthread_mutex_lock(&g_ps.clk_mu);
            new_paused = !__atomic_load_n(&g_ps.paused, __ATOMIC_RELAXED);
            __atomic_store_n(&g_ps.paused, new_paused, __ATOMIC_RELEASE);
            if (!new_paused) {
                g_ps.audio_clock_wall = now_sec();
                g_ps.start_wall = now_sec() - g_ps.audio_clock;
            }
            pthread_mutex_unlock(&g_ps.clk_mu);
            if (g_ps.aq_ref) {
                if (new_paused) AudioQueuePause(g_ps.aq_ref);
                else AudioQueueStart(g_ps.aq_ref, NULL);
            }
            return;
        } else if (ch == 'f' || ch == 'F') {
            NSWindow *w = (NSWindow *)g_ps.win_obj;
            if (w) {
                NSInteger cur = [w level];
                [w setLevel:(cur == NSFloatingWindowLevel ? NSNormalWindowLevel : NSFloatingWindowLevel)];
            }
            return;
        } else if (ch == 'q' || ch == 'Q' || ch == 27) {
            __atomic_store_n(&g_ps.quit_flag, 1, __ATOMIC_RELEASE);
            pq_abort(&g_ps.vq);
            pq_abort(&g_ps.aq);
            ring_abort(&g_ps.pcm_ring);
            [NSApp terminate:nil];
            return;
        }
    }
    [super keyDown:event];
}
@end

@interface OFCAppDelegate : NSObject
@end

@implementation OFCAppDelegate
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    (void)n;
    ProcessSerialNumber psn = { 0, kCurrentProcess };
    SetFrontProcess(&psn);
    [NSApp activateIgnoringOtherApps:YES];
    NSWindow *w = (NSWindow *)g_ps.win_obj;
    if (w) {
        [w setLevel:NSFloatingWindowLevel];
        [w center];
        [w makeKeyAndOrderFront:nil];
        [w orderFrontRegardless];
    }
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    (void)sender;
    return YES;
}
- (void)windowWillClose:(NSNotification *)n {
    (void)n;
    __atomic_store_n(&g_ps.quit_flag, 1, __ATOMIC_RELEASE);
    pq_abort(&g_ps.vq);
    pq_abort(&g_ps.aq);
    ring_abort(&g_ps.pcm_ring);
}
@end

/* ---------- Worker Threads ---------- */
static void *demux_thread(void *arg) {
    PlayerState *ps = (PlayerState *)arg;
    while (!ps->quit_flag) {
        AVPacket *pkt = av_packet_alloc();
        int ret = av_read_frame(ps->fmt_ctx, pkt);
        if (ret < 0) {
            av_packet_free(&pkt);
            break;
        }
        if (pkt->stream_index == ps->v_idx) {
            if (pq_push(&ps->vq, pkt) < 0) { av_packet_free(&pkt); break; }
        } else if (!ps->a_fmt_ctx && pkt->stream_index == ps->a_idx && ps->audio_ok) {
            ps->audio_pkts++;
            if (pq_push(&ps->aq, pkt) < 0) { av_packet_free(&pkt); break; }
        } else {
            av_packet_free(&pkt);
        }
    }
    pq_eof(&ps->vq);
    if (!ps->a_fmt_ctx) pq_eof(&ps->aq);
    ps->eof_all = 1;
    return NULL;
}

static void *audio_demux_thread(void *arg) {
    set_thread_affinity_tag(2);
    PlayerState *ps = (PlayerState *)arg;
    while (!ps->quit_flag) {
        AVPacket *pkt = av_packet_alloc();
        int ret = av_read_frame(ps->a_fmt_ctx, pkt);
        if (ret < 0) {
            av_packet_free(&pkt);
            break;
        }
        if (pkt->stream_index == ps->a_sep_idx && ps->audio_ok) {
            ps->audio_pkts++;
            if (pq_push(&ps->aq, pkt) < 0) { av_packet_free(&pkt); break; }
        } else {
            av_packet_free(&pkt);
        }
    }
    pq_eof(&ps->aq);
    return NULL;
}

static void *audio_thread(void *arg) {
    set_thread_affinity_tag(2);
    PlayerState *ps = (PlayerState *)arg;
    AVFrame *f = av_frame_alloc();
    while (!ps->quit_flag) {
        AVPacket *pkt = pq_pop(&ps->aq);
        if (!pkt) break;
        if (avcodec_send_packet(ps->a_ctx, pkt) == 0) {
            while (avcodec_receive_frame(ps->a_ctx, f) == 0) {
                if (f->pts != AV_NOPTS_VALUE) {
                    double pts = f->pts * av_q2d(ps->a_tb);
                    pthread_mutex_lock(&ps->clk_mu);
                    if (!ps->audio_started_pts) {
                        ps->audio_base_pts = pts;
                        ps->audio_started_pts = 1;
                    }
                    ps->audio_clock = pts;
                    ps->audio_clock_wall = now_sec();
                    pthread_mutex_unlock(&ps->clk_mu);
                }
                push_audio_frame(ps, f);
                av_frame_unref(f);
            }
        }
        av_packet_free(&pkt);
    }
    av_frame_free(&f);
    return NULL;
}

static void *video_thread(void *arg) {
    set_thread_affinity_tag(2);
    PlayerState *ps = (PlayerState *)arg;
    AVFrame *f = av_frame_alloc();
    double t_log = now_sec();
    int shown_win = 0;

    while (!ps->quit_flag) {
        while (ps->paused && !ps->quit_flag) usleep(15000);
        AVPacket *pkt = pq_pop(&ps->vq);
        if (!pkt) break;
        if (avcodec_send_packet(ps->v_ctx, pkt) == 0) {
            while (!ps->quit_flag && avcodec_receive_frame(ps->v_ctx, f) == 0) {
                double pts = (f->best_effort_timestamp != AV_NOPTS_VALUE)
                    ? f->best_effort_timestamp * av_q2d(ps->v_tb)
                    : ps->last_vpts;
                ps->last_vpts = pts;

                double clk = get_master_clock(ps);
                double diff = pts - clk;
                if (diff < -0.200 && ps->frames_shown > 10 && !(f->flags & AV_FRAME_FLAG_KEY)) {
                    ps->frames_dropped++;
                    av_frame_unref(f);
                    continue;
                }
                if (diff > 0.004 && diff < 1.0) {
                    usleep((useconds_t)(diff * 1e6));
                }

                if (f->format == AV_PIX_FMT_YUV420P || f->format == AV_PIX_FMT_YUVJ420P) {
                    int back = 0;
                    pthread_mutex_lock(&ps->fb_mu);
                    for (int cand = 0; cand < 3; cand++) {
                        if (cand != ps->front_buf && cand != ps->draw_buf) {
                            back = cand;
                            break;
                        }
                    }
                    pthread_mutex_unlock(&ps->fb_mu);
                    yuv420p_to_bgra(f, ps->rgb_buf[back], ps->out_w, ps->out_h);
                    pthread_mutex_lock(&ps->fb_mu);
                    ps->front_buf = back;
                    ps->rgb_w = ps->out_w;
                    ps->rgb_h = ps->out_h;
                    ps->frame_ready = 1;
                    pthread_mutex_unlock(&ps->fb_mu);

                    NSView *v = (NSView *)ps->view_obj;
                    [v performSelectorOnMainThread:@selector(setNeedsDisplay:)
                                        withObject:[NSNumber numberWithBool:YES]
                                     waitUntilDone:NO];
                    ps->frames_shown++;
                    shown_win++;
                }

                double t_now = now_sec();
                if (t_now - t_log >= 2.0) {
                    fprintf(stderr, "[OFC-VIDPLAY] pts=%.2fs frames=%d dropped=%d fps=%.1f audio_pkts=%d vq=%d aq=%d\n",
                            pts, ps->frames_shown, ps->frames_dropped,
                            (double)shown_win / (t_now - t_log),
                            ps->audio_pkts, ps->vq.count, ps->aq.count);
                    fflush(stderr);
                    t_log = t_now;
                    shown_win = 0;
                }
                av_frame_unref(f);
            }
        }
        av_packet_free(&pkt);
    }
    av_frame_free(&f);
    fprintf(stderr, "[OFC-VIDPLAY] video EOF frames=%d dropped=%d last_pts=%.2fs\n",
            ps->frames_shown, ps->frames_dropped, ps->last_vpts);
    fflush(stderr);
    if (ps->auto_quit && !ps->quit_flag) {
        [NSApp performSelectorOnMainThread:@selector(terminate:) withObject:nil waitUntilDone:NO];
    }
    return NULL;
}

int main(int argc, const char *argv[]) {
    memset(&g_ps, 0, sizeof(g_ps));
    g_ps.v_idx = -1;
    g_ps.a_idx = -1;
    g_ps.a_sep_idx = -1;
    g_ps.audio_fd = -1;
    g_ps.max_width = 854;
    g_ps.draw_buf = -1;
    snprintf(g_ps.title, sizeof(g_ps.title), "OFC-Video (Isolated PPC32 AltiVec)");
    pthread_mutex_init(&g_ps.clk_mu, NULL);
    pthread_mutex_init(&g_ps.fb_mu, NULL);
    pq_init(&g_ps.vq, MAX_VPKTS);
    pq_init(&g_ps.aq, MAX_APKTS);
    ring_init(&g_ps.pcm_ring);

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--title") == 0 && i + 1 < argc) {
            snprintf(g_ps.title, sizeof(g_ps.title), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--max-width") == 0 && i + 1 < argc) {
            g_ps.max_width = atoi(argv[++i]);
            if (g_ps.max_width < 160) g_ps.max_width = 160;
            else if (g_ps.max_width > 1920) g_ps.max_width = 1920;
        } else if (strcmp(argv[i], "--auto-quit") == 0) {
            g_ps.auto_quit = 1;
        } else if (strcmp(argv[i], "--audio-fd") == 0 && i + 1 < argc) {
            g_ps.audio_fd = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--audio-file") == 0 && i + 1 < argc) {
            snprintf(g_ps.audio_path, sizeof(g_ps.audio_path), "%s", argv[++i]);
        } else if (strcmp(argv[i], "-") == 0) {
            g_ps.use_stdin = 1;
            snprintf(g_ps.input_path, sizeof(g_ps.input_path), "-");
        } else if (argv[i][0] != '-') {
            snprintf(g_ps.input_path, sizeof(g_ps.input_path), "%s", argv[i]);
        }
    }

    if (!g_ps.input_path[0]) {
        fprintf(stderr, "Usage: ofc-vidplay [--title NAME] [--max-width N] [--auto-quit] <file|->\n");
        return 2;
    }

    av_log_set_level(AV_LOG_WARNING);
    g_ps.fmt_ctx = avformat_alloc_context();
    int ret;
    FILE *in_fp = NULL;
    if (g_ps.use_stdin) {
        g_ps.avio_buf = (uint8_t *)av_malloc(AVIO_BUF_SZ);
        g_ps.avio_ctx = avio_alloc_context(g_ps.avio_buf, AVIO_BUF_SZ, 0, &g_ps, stdin_read_packet, NULL, NULL);
        g_ps.fmt_ctx->pb = g_ps.avio_ctx;
        g_ps.fmt_ctx->flags |= AVFMT_FLAG_CUSTOM_IO;
        ret = avformat_open_input(&g_ps.fmt_ctx, NULL, NULL, NULL);
    } else {
        in_fp = fopen(g_ps.input_path, "rb");
        if (!in_fp) {
            fprintf(stderr, "[OFC-VIDPLAY] ERROR: fopen failed: %s\n", g_ps.input_path);
            return 1;
        }
        g_ps.avio_buf = (uint8_t *)av_malloc(AVIO_BUF_SZ);
        g_ps.avio_ctx = avio_alloc_context(g_ps.avio_buf, AVIO_BUF_SZ, 0, in_fp, file_read_packet, NULL, file_seek_cb);
        g_ps.fmt_ctx->pb = g_ps.avio_ctx;
        g_ps.fmt_ctx->flags |= AVFMT_FLAG_CUSTOM_IO;
        ret = avformat_open_input(&g_ps.fmt_ctx, NULL, NULL, NULL);
    }
    if (ret < 0) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: avformat_open_input failed (%d)\n", ret);
        return 1;
    }
    if (avformat_find_stream_info(g_ps.fmt_ctx, NULL) < 0) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: avformat_find_stream_info failed\n");
        return 1;
    }

    for (unsigned i = 0; i < g_ps.fmt_ctx->nb_streams; i++) {
        AVCodecParameters *cp = g_ps.fmt_ctx->streams[i]->codecpar;
        if (cp->codec_type == AVMEDIA_TYPE_VIDEO && g_ps.v_idx < 0) g_ps.v_idx = (int)i;
        else if (cp->codec_type == AVMEDIA_TYPE_AUDIO && g_ps.a_idx < 0) g_ps.a_idx = (int)i;
    }
    if (g_ps.v_idx < 0) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: No video stream found\n");
        return 1;
    }

    AVStream *vs = g_ps.fmt_ctx->streams[g_ps.v_idx];
    const AVCodec *vc = avcodec_find_decoder(vs->codecpar->codec_id);
    if (!vc) { fprintf(stderr, "[OFC-VIDPLAY] ERROR: No video decoder\n"); return 1; }
    g_ps.v_ctx = avcodec_alloc_context3(vc);
    avcodec_parameters_to_context(g_ps.v_ctx, vs->codecpar);
    g_ps.v_ctx->thread_count = 3;
    g_ps.v_ctx->thread_type = FF_THREAD_SLICE | FF_THREAD_FRAME;
    if (avcodec_open2(g_ps.v_ctx, vc, NULL) < 0) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: avcodec_open2 video failed\n");
        return 1;
    }
    g_ps.v_tb = vs->time_base;
    g_ps.vid_w = g_ps.v_ctx->width;
    g_ps.vid_h = g_ps.v_ctx->height;
    if (g_ps.vid_w <= 0 || g_ps.vid_h <= 0) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: Invalid video dimensions %dx%d\n", g_ps.vid_w, g_ps.vid_h);
        return 1;
    }
    g_ps.out_w = (g_ps.vid_w > g_ps.max_width) ? g_ps.max_width : g_ps.vid_w;
    g_ps.out_w &= ~1;
    if (g_ps.out_w < 2) g_ps.out_w = 2;
    g_ps.out_h = (int)(((int64_t)g_ps.vid_h * g_ps.out_w) / g_ps.vid_w) & ~1;
    if (g_ps.out_h < 2) g_ps.out_h = 360;

    g_ps.rgb_buf[0] = (uint8_t *)calloc((size_t)g_ps.out_w * (size_t)g_ps.out_h * 4, 1);
    g_ps.rgb_buf[1] = (uint8_t *)calloc((size_t)g_ps.out_w * (size_t)g_ps.out_h * 4, 1);
    g_ps.rgb_buf[2] = (uint8_t *)calloc((size_t)g_ps.out_w * (size_t)g_ps.out_h * 4, 1);
    if (!g_ps.rgb_buf[0] || !g_ps.rgb_buf[1] || !g_ps.rgb_buf[2]) {
        fprintf(stderr, "[OFC-VIDPLAY] ERROR: Out of memory allocating triple framebuffers\n");
        return 1;
    }

    FILE *a_in_fp = NULL;
    if (g_ps.audio_fd >= 0 || g_ps.audio_path[0]) {
        g_ps.a_fmt_ctx = avformat_alloc_context();
        int aret = -1;
        if (g_ps.audio_fd >= 0) {
            a_in_fp = fdopen(g_ps.audio_fd, "rb");
            if (a_in_fp) {
                g_ps.a_avio_buf = (uint8_t *)av_malloc(AVIO_BUF_SZ);
                g_ps.a_avio_ctx = avio_alloc_context(g_ps.a_avio_buf, AVIO_BUF_SZ, 0, a_in_fp, file_read_packet, NULL, NULL);
                g_ps.a_fmt_ctx->pb = g_ps.a_avio_ctx;
                g_ps.a_fmt_ctx->flags |= AVFMT_FLAG_CUSTOM_IO;
                aret = avformat_open_input(&g_ps.a_fmt_ctx, NULL, NULL, NULL);
            }
        } else {
            a_in_fp = fopen(g_ps.audio_path, "rb");
            if (a_in_fp) {
                g_ps.a_avio_buf = (uint8_t *)av_malloc(AVIO_BUF_SZ);
                g_ps.a_avio_ctx = avio_alloc_context(g_ps.a_avio_buf, AVIO_BUF_SZ, 0, a_in_fp, file_read_packet, NULL, file_seek_cb);
                g_ps.a_fmt_ctx->pb = g_ps.a_avio_ctx;
                g_ps.a_fmt_ctx->flags |= AVFMT_FLAG_CUSTOM_IO;
                aret = avformat_open_input(&g_ps.a_fmt_ctx, NULL, NULL, NULL);
            }
        }
        if (aret == 0 && avformat_find_stream_info(g_ps.a_fmt_ctx, NULL) >= 0) {
            for (unsigned i = 0; i < g_ps.a_fmt_ctx->nb_streams; i++) {
                if (g_ps.a_fmt_ctx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_AUDIO) {
                    g_ps.a_sep_idx = (int)i;
                    break;
                }
            }
        }
        if (g_ps.a_sep_idx < 0) {
            fprintf(stderr, "[OFC-VIDPLAY] WARN: separate audio open failed, continuing without it\n");
            if (g_ps.a_fmt_ctx) avformat_close_input(&g_ps.a_fmt_ctx);
            if (g_ps.a_avio_ctx) { av_freep(&g_ps.a_avio_ctx->buffer); avio_context_free(&g_ps.a_avio_ctx); }
            if (a_in_fp) { fclose(a_in_fp); a_in_fp = NULL; }
        }
    }

    AVStream *as = NULL;
    if (g_ps.a_fmt_ctx && g_ps.a_sep_idx >= 0) {
        as = g_ps.a_fmt_ctx->streams[g_ps.a_sep_idx];
    } else if (g_ps.a_idx >= 0) {
        as = g_ps.fmt_ctx->streams[g_ps.a_idx];
    }
    const char *audio_status = "none";
    if (as) {
        const AVCodec *ac = avcodec_find_decoder(as->codecpar->codec_id);
        if (!ac) {
            audio_status = "no_decoder";
        } else {
            g_ps.a_ctx = avcodec_alloc_context3(ac);
            avcodec_parameters_to_context(g_ps.a_ctx, as->codecpar);
            if (avcodec_open2(g_ps.a_ctx, ac, NULL) != 0) {
                audio_status = "decoder_open_failed";
            } else {
                g_ps.a_tb = as->time_base;
                g_ps.sample_rate = g_ps.a_ctx->sample_rate;
                if (init_audio_queue(&g_ps, g_ps.sample_rate) == 0) {
                    g_ps.audio_ok = 1;
                    audio_status = "ON";
                } else {
                    audio_status = "audioqueue_failed";
                }
            }
        }
    }

    fprintf(stderr, "[OFC-VIDPLAY] OPEN OK: %s %dx%d -> %dx%d audio=%s(%dHz)\n",
            vc->name, g_ps.vid_w, g_ps.vid_h, g_ps.out_w, g_ps.out_h,
            audio_status, g_ps.sample_rate);
    fflush(stderr);

    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    ProcessSerialNumber psn = { 0, kCurrentProcess };
    TransformProcessType(&psn, kProcessTransformToForegroundApplication);
    SetFrontProcess(&psn);
    NSApplication *app = [NSApplication sharedApplication];
    if ([app respondsToSelector:@selector(setActivationPolicy:)]) {
        [app performSelector:@selector(setActivationPolicy:) withObject:(id)0];
    }
    OFCAppDelegate *del = [[OFCAppDelegate alloc] init];
    [app setDelegate:del];

    NSRect frame = NSMakeRect(120, 120, g_ps.out_w, g_ps.out_h);
    NSUInteger style = NSTitledWindowMask | NSClosableWindowMask | NSMiniaturizableWindowMask | NSResizableWindowMask;
    NSWindow *win = [[NSWindow alloc] initWithContentRect:frame styleMask:style backing:NSBackingStoreBuffered defer:NO];
    [win setTitle:[NSString stringWithUTF8String:g_ps.title]];
    [win setDelegate:del];
    [win setLevel:NSFloatingWindowLevel];
    [win center];

    OFCVideoView *view = [[OFCVideoView alloc] initWithFrame:NSMakeRect(0, 0, g_ps.out_w, g_ps.out_h)];
    [view setAutoresizingMask:NSViewWidthSizable | NSViewHeightSizable];
    [win setContentView:view];
    [win makeFirstResponder:view];
    [win makeKeyAndOrderFront:nil];
    [win orderFrontRegardless];
    [app activateIgnoringOtherApps:YES];

    g_ps.view_obj = (void *)view;
    g_ps.win_obj = (void *)win;
    g_ps.start_wall = now_sec();

    pthread_create(&g_ps.demux_th, NULL, demux_thread, &g_ps);
    g_ps.has_demux = 1;
    if (g_ps.a_fmt_ctx && g_ps.audio_ok) {
        pthread_create(&g_ps.admx_th, NULL, audio_demux_thread, &g_ps);
        g_ps.has_admx = 1;
    }
    if (g_ps.audio_ok) {
        pthread_create(&g_ps.adec_th, NULL, audio_thread, &g_ps);
        g_ps.has_adec = 1;
    }
    pthread_create(&g_ps.vdec_th, NULL, video_thread, &g_ps);
    g_ps.has_vdec = 1;

    [app run];

    __atomic_store_n(&g_ps.quit_flag, 1, __ATOMIC_RELEASE);
    pq_abort(&g_ps.vq);
    pq_abort(&g_ps.aq);
    ring_abort(&g_ps.pcm_ring);
    if (g_ps.has_demux) pthread_join(g_ps.demux_th, NULL);
    if (g_ps.has_admx) pthread_join(g_ps.admx_th, NULL);
    if (g_ps.has_vdec) pthread_join(g_ps.vdec_th, NULL);
    if (g_ps.has_adec) pthread_join(g_ps.adec_th, NULL);
    if (g_ps.aq_ref) { AudioQueueStop(g_ps.aq_ref, true); AudioQueueDispose(g_ps.aq_ref, true); }
    pq_clear(&g_ps.vq);
    pq_clear(&g_ps.aq);
    if (g_ps.v_ctx) avcodec_free_context(&g_ps.v_ctx);
    if (g_ps.a_ctx) avcodec_free_context(&g_ps.a_ctx);
    if (g_ps.fmt_ctx) avformat_close_input(&g_ps.fmt_ctx);
    if (g_ps.avio_ctx) { av_freep(&g_ps.avio_ctx->buffer); avio_context_free(&g_ps.avio_ctx); }
    if (in_fp) fclose(in_fp);
    if (g_ps.a_fmt_ctx) avformat_close_input(&g_ps.a_fmt_ctx);
    if (g_ps.a_avio_ctx) { av_freep(&g_ps.a_avio_ctx->buffer); avio_context_free(&g_ps.a_avio_ctx); }
    if (a_in_fp) fclose(a_in_fp);
    free(g_ps.rgb_buf[0]);
    free(g_ps.rgb_buf[1]);
    free(g_ps.rgb_buf[2]);
    [pool release];
    return 0;
}
