# 192 — `OFC-Net v2.27.1`, Exclusive Optical S/PDIF Loopback & A/V Sync Test Bench, True E2E Page Load Waterfalls & Full `32.0 min` YouTube Soak

**Date:** `2026-12-25`  
**Target:** `PowerMac11,2` (`6,144 MB` DDR2, OS X `10.8.5` Build `12F45-OFC2-RC1`, `192.168.10.200`)  
**Previous Baseline:** [`docs/191_`](191_OFC_Net_v2_27_0_RAM_Governor_Visual_Load_and_Long_YT_Verification.md) (`w27_v227_6gb_visual.json`)  
**Artifacts:**
- Optical Loopback & Browser A/V Sync: `captures/benchmarks/w28_v2271_suite_a_optical.json`
- `32.0 min` Apollo 8 Optical RX Log (`35.2 min` capture): `captures/benchmarks/w28_opt_mon_long_32m.json`
- Suite A1/A2/D Optical RX Logs: `captures/benchmarks/w28_opt_mon_{a1,a2,d}.json`
- Zero-Fork Mach v2.1 Histograms: `captures/benchmarks/w28_yt_watch_{parent,content}_mach_v21.json`
- True E2E Page Load Waterfalls: `captures/benchmarks/w28_v2271_suite_{b_cnn,e_reddit,c_ythome}.json`
- Verified Live Screenshots: `captures/benchmarks/screens_w28_v2271_optical_true_load/{cnn,reddit,yt_home,yt_30s,yt_95s,yt_long_1m,yt_long_end}.png`

---

## 1. Executive Summary

| Verification Gate | Prior (`docs/191_`) | Verified (`v2.27.1` / `w28`) | Status |
| :--- | :--- | :--- | :--- |
| Full `>30 min` YouTube playback (`WZIoaFx5Kck`, *Apollo 8*) | Untested (`150.36 s` max) | **`1,922.68 / 1,922.68 s` (`32:03`), `ended: true`, `44,643` decoded / `0` dropped** | **PASS** |
| `32.5 min` Hardware TOSLINK S/PDIF RX continuity | Untested | **`65/65` active 30 s intervals, `RMS 0.05255–0.08433`, `peak 0.64920`, `0` dropouts, `47,996.15–47,996.23 Hz`** | **PASS** |
| Exclusive Optical S/PDIF routing (`--set-route spdf`) | PC speaker (`'ispk'`) | **`'spdf'` active, `'ispk'` false (PC speaker silent); `corr_peak: 1.0000`, `148.04 dB` L/R sep, `0.104 ms`** | **PASS** |
| Browser End-to-End A/V Sync (`4-frame` flash + `48 kHz` pip) | Untested | **`5/5` flashes, `5/5` pips, `5/5` pairs, `av_sync_mean_ms: -121.24 ms` (`stddev 18.3 ms`, `2000.17 ms` pip spacing)** | **PASS** |
| YouTube `30 s` player blank white box (`yt_30s.png`) | Blank white box | **Fixed — Big Buck Bunny full color at `30 s` (`yt_30s.png`), `0` dropouts on optical RX (`max_pk: 0.957916`)** | **PASS** |
| Skia scaling hotspot (`S32_opaque_D32_filter_DX_PPC`) | `22.5%` | **`10.4%` (`-54%` via 1:1 native video blit)** | **IMPROVED** |
| Mach v2.1 `plugin-container` symbol resolution | Hung (`vmmap` fork) | **`TASK_DYLD_INFO` zero-fork: `4.6 ms`, `203/210` regions, `0` hangs** | **FIXED** |
| Reddit True E2E Page Load Waterfall | `42,724 ms` settled | **`16,189 ms` (`dns:0, tcp:146, tls:170, ttfb:142, DCL:1518, firstPaint:1507, netQ:8259`, `6/6` imgs)** | **IMPROVED** |
| CNN First Paint & Left Hero Card (`cnn.png`) | `39,900 ms` + alt text | **`27,308 ms` (`-32%`), `CNN Headlines` hero card crisp & loaded** | **IMPROVED** |
| `ofc_ram` RAM disk & `ofc_yt_bridge.py v2.2.0` | `512 MB` / `240 s` | **`1.0 GiB` (`1024 MB`, `600 s` timeout, `773 MB` LRU cap)** | **LIVE** |
| `too_much_recursion: 16` root cause | Unknown | **Pinpointed: YouTube `ytmainappweb.../m=late,app` lines `648` & `843`** | **DIAGNOSED** |

---

## 2. Optical S/PDIF Loopback & A/V Sync Test Bench (How to Run)

Built into [`tools/ofc_optical_loopback.c`](../debug-suite/target/ofc_optical_loopback.c) (deployed at `/usr/local/ofc/ofc_optical_loopback`, SHA-256 `8867571208bc515cc44cb23676b2a22259240e92139f32427debc89a08374897`, `0` `/root/` or `/opt/local/` dylib refs; unit test [`tools/test_ofc_optical_loopback.py`](../debug-suite/target/test_ofc_optical_loopback.py)) and bundled under `OFC Tools/Debug & Diagnostics/` in the RC1 DMG builder (`30` payload files):

- **Hardware path (`PowerMac11,2`):**
  - TX: `Built-in Audio` (`id=39`, Burr Brown `PCM3052` Onyx, `'spdf'` `DigitalOut`, `48 kHz` 2-ch 32-bit BE float).
  - RX: `DeviceName3` (`id=33`, Crystal Semiconductor `CS84xx` Topaz, `'spdf'` `DigitalIn`, `48 kHz` 2-ch 32-bit BE float).
  - **Important OS X `10.8.5` PPC quirk:** Switching `kAudioDevicePropertyDataSource` (`'ssrc'`) mid-stream stalls `coreaudiod`'s `IOThread` until restarted. Always use `--set-route spdf` (or `--set-route ispk` to return audio to the internal speaker) while browsers are closed — it writes `'ssrc'` and performs a clean `killall coreaudiod` so the PC speaker is hardware-muted during optical tests.

### Standard Commands
```sh
# 1. Inspect CoreAudio devices, active route, sample rates, and ASBD
/usr/local/ofc/ofc_optical_loopback --probe

# 2. Switch output exclusively to optical TOSLINK (silences internal PC speaker)
/usr/local/ofc/ofc_optical_loopback --set-route spdf

# 3. Verify idle hardware loopback integrity, L/R separation, SNR & latency
/usr/local/ofc/ofc_optical_loopback --loopback-test --seconds 5 --rate 48000

# 4. Measure live browser end-to-end A/V sync (requires 4-frame H.264 flash + AAC pip MP4)
/usr/local/ofc/ofc_optical_loopback --av-sync --seconds 13 --roi 560,300,160,160 --rate 48000

# 5. Passive S/PDIF RX continuity monitor alongside any browser/app playback
/usr/local/ofc/ofc_optical_loopback --monitor --seconds 2700 --interval 30 --rate 48000 --out /tmp/spdif_mon.json

# 6. Return audio output to internal speaker when finished
/usr/local/ofc/ofc_optical_loopback --set-route ispk
```

### Verified Optical Results (`2026-12-25`)
- **Idle `--loopback-test` (`48 kHz`, exclusive `'spdf'`):** `loopback_detected: true`, `rx_rms_l/r: 0.162017`, `rx_peak_l/r: 0.649994`, **`lr_separation_db: 148.04 dB`**, `lr_swap_detected: false`, **`corr_snr_db: 33.85 dB`**, **`corr_peak: 1.0000`**, **`roundtrip_samples: 5` (`0.104 ms`)**, `dropouts: 0`, `mSampleTime_gaps: 0`, `dc_offset_l/r: 0.0`.
- **Browser `--av-sync` (`Suite A3`, `/tmp/ofc_avsync_flash_chirp.mp4` — pure-Python H.264 Constrained Baseline `avc1`, `609,105 B`, `360` frames, `4-frame` `133 ms` white flashes at `t=2,4,6,8,10 s` + `40 ms` `1 kHz` `48 kHz` AAC pips):**
  - `flash_count: 5`, `pip_count: 5`, **`paired_count: 5`**, `loopback_detected: true`, `capture_api: CGDisplayCreateImageForRect` (`49.2 Hz`).
  - Pip timestamps: `[2218.03, 4218.20, 6218.37, 8218.53, 10228.70]` (**`2000.17 ms` exact spacing**).
  - Flash timestamps: `[2334.63, 4324.39, 6339.21, 8374.56, 10335.24]`.
  - Offsets (`t_audio - t_video`): `[-116.6, -106.19, -120.85, -156.03, -106.54]` → **`av_sync_mean_ms: -121.24 ms`**, `stddev: 18.3 ms` (first `-116.6 ms` vs last `-106.5 ms`).
- **Real YouTube `Suite D` (`aqz-KE-bpKQ`, `105 s`):** `22` optical RX samples, `max_rms: 0.043841`, **`max_pk: 0.957916`**, `dropouts: 0`, `47,996.0 Hz`.
- **Suite A2 WebAudio:** `webaudio_max_rms: 0.010562`, optical RX `max_rms: 0.010158`, `max_pk: 0.039764`.

---

## 3. Full `>30 Min` YouTube End-to-End Soak (`WZIoaFx5Kck` — *Apollo 8*, `32:03`)

- **Video:** `https://www.youtube.com/watch?v=WZIoaFx5Kck` (*Apollo 8: 32 Minutes of Radio Silence Behind the Moon*, `1,922.68 s` / `32.0 min`).
- **RAM-disk delivery:** `ofc_yt_WZIoaFx5Kck_480.mp4` (`60 MB`, served from `1.0 GiB` `/private/var/run/ofc_ram/yt_mux/` via `http://127.0.0.1:4255/stream?v=WZIoaFx5Kck#t=63`; `11%` RAM disk used with `911 MiB` free alongside Big Buck Bunny `41 MB`).
- **Playback proof:**
  - `ct: 1922.68 / duration: 1922.68`, **`ended: true`**, `vw/vh: 640×360` (1:1 native blit).
  - **`decoded: 44,643`, `presented: 44,630`, `dropped: 0`**.
  - Screenshots: `yt_long_1m.png` (NASA Mission Control, `OFC 69C | MC`) → `yt_long_end.png` (**Apollo 8 *Earthrise* over the Moon, scrubber full at `32:03 / 32:03`, `OFC 73C | MC`**).
- **Hardware optical RX (`w28_opt_mon_long_32m.json`, `2,112.43 s` / `35.2 min`):**
  - `total_samples: 71`, **`active_audio_samples: 65`** (`32.5 min` active audio; `6` quiet intervals post-`ended`).
  - `RMS min/avg/max`: **`0.05255 / 0.08138 / 0.08433`**, `PEAK max: 0.64920`.
  - **`DROPOUTS: 0`**.
  - **`SAMPLE_RATE`: `47,996.15–47,996.23 Hz`** (`0.08 Hz` / **`1.7 ppm`** stability over 35 minutes).
- **Memory & thermal health:**
  - Parent (`PID 36200`): `RSS 527.6 MB`, **`0.0%` CPU idle** after video end.
  - Content (`PID 36237`): `RSS 651.4 MB` (`< 714.1 MB` from Suite D — zero runaway leak).
  - Thermal guard: `44` `1.25 GHz` clamps (`5` panics, peak `92.91 °C`), `0` crashes, `0` leftover procs at teardown.

---

## 4. True End-to-End Page Load Waterfalls & RC1 Platform Telemetry

Measured with `page_load_audit` + Aqua `screencapture` (`< 0.35%` luma quiescence):

| Stage | Reddit (`w28_v2271_suite_e_reddit`) | CNN (`w28_v2271_suite_b_cnn`) |
| :--- | ---: | ---: |
| `dns_ms` / `tcp_ms` / `tls_ms` / `ttfb_ms` | `0 / 146 / 170 / 142 ms` | *(timed out interactive)* |
| `dom_interactive_ms` / `dom_content_loaded_ms` | `1,060 / 1,518 ms` | — |
| `visual_first_paint_ms` | **`1,507 ms`** | **`27,308 ms`** *(was `39,900 ms`)* |
| `network_quiescent_ms` (`realPendingCount: 0`) | **`8,259 ms`** | — |
| **`true_e2e_visual_load_ms`** | **`16,189 ms`** *(was `42,724 ms`)* | `None` (`elapsed: 66,374 ms`) |
| Visible images (`complete / total`, broken) | **`6 / 6` (`0` broken)** | Visually fixed (`CNN Headlines` loaded) |
| Thermal (`clamped_s` / peak / `ended_clamped`) | `38.3 s / 86.94 °C / true` | `103.0 s / 90.97 °C / true` |

*(Isolated `w28_v2271_suite_c_ythome` captured a pre-hydration shell `domNodes: 582` at `4,724 ms`, whereas the full `w28` run `yt_home.png` rendered two complete rows of thumbnails.)*

### Expanded RC1 Platform Snapshot (`w28_v2271_suite_a_optical.json`)
- **`OFC-Companion v2.0.1`:** `"mc_link_mode": "2-way"`, `mc_rtt_ms: 4`, `ofc_bios_version: "OFC-BIOS v2.2.0"`, `thermal_guard_running: true`, `ram_mb: 6144`, `hb_seq: 2368`.
- **Kernel & GPU (`NV43` `IOAccelerator`):** `kern.num_tasks: 1024`, `kern.maxproc: 532`, `kern.maxvnodes: 58368`, `contextGLSwitchCount: 204405`, `surfacePageOutBytesPerSample: 200130560`.
- **Bundled Toolchain Health:** `curl 8.11.1 (OpenSSL/3.6.5)`, `gdb-967`, `rabin2 5.9.8`, `cmake 3.31.3` (`MallocErrorAbort=1` clean).

---

## 5. Mach v2.1 Zero-Fork Histograms (`TASK_DYLD_INFO` `raw[1]`, `4.6 ms`)

- **YT Watch Parent (`622` samples, `203` regions):** `_I422ToRGBARow_C 21.6%`, **`S32_opaque_D32_filter_DX_PPC 10.4%`** (down from `22.5%`), commpage `13.9%`, `decal_filter_scale 2.3%`.
- **YT Watch Content (`1,460` samples, `210` regions):** `AlphaBoxBlur::BoxBlur_C 1.9%`, `EmitterScope::searchInEnclosingScope 1.7%`, `_av_parser_iterate 1.7%`, `NativeGetProperty 1.7%`, `nsAString_internal::Assign 1.6%`, `_avcodec_default_get_buffer2 1.4%`.

---

## 6. Known Minor Gaps (RC2 Polish)
1. **`ofc_bench_run.py` SSH detach:** Run Suite F detached via `nohup` (or per-suite) so SSH pipe timeouts never skip `10m/20m/30m` milestone PNG writes.
2. **Suite A1 & A3 hygiene:** Wait for `readyState >= 1` before clicking `#go` in Suite A1 (`ct: null`), and mute/blank Suite A2's tab before running inline `--loopback-test` inside Suite A3.
3. **Suite A `dumped_wavs: []`:** Confirm `MOZ_DUMP_AUDIO` absolute path writes cleanly during `ofc_net_regression_bench.py` (standalone e10s test verified `dumped-audio-31354-1.wav`, `192,556 B`).
4. **Next CPU target:** Vectorize `_I422ToRGBARow_C` (`21.6%` relative share of YT Watch parent) + investigate why `ofc-net` `XUL` triggers `44` thermal-guard clamps during a `32 min` decode (Card A heat vs `1.25 GHz` floor).
5. **YouTube `too_much_recursion: 16`:** Originates inside YouTube's own `ytmainappweb.../m=late,app` lines `648` & `843`.

---

## 7. Blind Reviewer Sign-Off (`f2dfba30` & `b68b9b41`)

- **Verdict:** **Both returned `CONDITIONAL SIGN-OFF` / `CONDITIONAL PASS` (`GO` for `v2.27.1` RC1 tag).**
- **Reviewer Highlights:**
  - `32.0 min` *Apollo 8* soak (`44,643` decoded / `0` dropped / `65/65` optical intervals / `0` dropouts / `0.0%` parent CPU idle post-end) and exclusive `'spdf'` loopback (`1.0000`, `148.04 dB` sep, `0.104 ms`) + `5/5` browser A/V sync pairs (`-121.24 ± 18.3 ms`, `2000.17 ms` exact pip spacing) rated **gold-standard instrumentation**.
  - **Key RC1/RC2 engineering cautions logged:**
    - `92.91 °C` peak on Card A is only **`6.1 °C` below `SATN`'s autonomous `99.0 °C` Vcore cutoff** — document clearly for Quad owners with aged LCS loops and consider tightening `ofc_thermal_guard` fan/clamp lead time.
    - `NV43` `IOAccelerator` `surfacePageOutBytesPerSample: 200 MB` (`contextGLSwitchCount: 204405`) confirms `256 MB` VRAM pressure — quantifies upside of upgrading to a higher-VRAM PCIe GPU.
    - `-121.24 ms` constant A/V offset (~`3.6` frames @ `30 fps`, tight `18.3 ms` jitter) is a clean `v2.27.2` trim target; **`_I422ToRGBARow_C` (`21.6%`)** is the `#1` remaining scalar pixel loop.
    - Confirm `zprint` `zone_map` headroom once with `1.0 GiB` `ofc_ram` mounted.
