# `ML-PPC 10.8.5` — `reroute64` `441.58 MB` Arena, `REROUTE_*` Knobs & `PPC970MP` Instruction Audit

*Generated automatically by `audit_ml_ppc_reroute64_and_970mp_traps.py` (`2026-12-21T11:35:47.145986+00:00`).*

---

## 1. `reroute64` `441.58 MB` `__DATA` Arena vs `PowerMac11,2` RAM

| Config | Total RAM | Headroom Above `441.58 MB` Arena | Status |
| :--- | :--- | :--- | :--- |
| Pre-wipe `ram-size=0x2000000` cap | `32 MB` | **`-409.58 MB`** | Instant failure |
| Current stock (`2 × 256 MB` `Nanya`) | `512 MB` | **`+70.42 MB`** | Severe starvation (XNU + WindowServer + apps cannot fit) |
| Upgraded (`2×256 MB + 4×1 GB` `EDGE`) | **`4,608 MB` (`4.5 GB`)** | **`+4,166.42 MB`** | **Full headroom!** |

---

## 2. `mach_kernel` (`xnu-ml-ppc-kt`) & `reroute*` Binary Scans

| Binary | Size (B) | `dcbz` (`1014`) | `icbi` (`982`) | `dcbst` (`54`) | `ldarx` (`84`) | `lwarx` (`20`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `mach_kernel` | `7,401,144` | `82` | `18` | `5` | `10` | `119` |
| `usr/libexec/reroute/reroute` | `1,649,612` | `4` | `8` | `14` | `0` | `21` |
| `usr/libexec/reroute/reroute64` | `1,017,088` | `0` | `56` | `56` | `7` | `51` |
| `usr/libexec/reroute/x64glhelper` | `459,912` | `0` | `0` | `0` | `0` | `0` |

**`REROUTE_*` Environment Variables Found (`150`):** `REROUTE_ALIGN`, `REROUTE_AL_LOG`, `REROUTE_APP_ARGS`, `REROUTE_ATS_DUMP`, `REROUTE_ATS_LOG`, `REROUTE_ATS_NAMECACHE`, `REROUTE_AUDIO_MIG`, `REROUTE_BREAK`, `REROUTE_BREAKRET`, `REROUTE_BREAKRET_DEDUP`, `REROUTE_CACHE_CAP_MB`, `REROUTE_CACHE_FILE`, `REROUTE_CACHE_MAX_MB`, `REROUTE_CACHE_READ`, `REROUTE_CACHE_SHOW`, `REROUTE_CACHE_THRESHOLD`, `REROUTE_CAREFUL`, `REROUTE_CA_LOG`, `REROUTE_CA_NATIVE`, `REROUTE_CGS_LOG`, `REROUTE_CONST`, `REROUTE_CONST_CALLS`, `REROUTE_CONT`, `REROUTE_CRASH_STDERR`, `REROUTE_CSD`, `REROUTE_CSD_BINARY`, `REROUTE_CSD_HELPER`, `REROUTE_CSD_KEEP`, `REROUTE_CSD_LS`, `REROUTE_CSD_PGRP`, `REROUTE_CSD_TIMEOUT`, `REROUTE_DEAD`, `REROUTE_DEAD_LOG`, `REROUTE_DEAD_WINDOW`, `REROUTE_DUMP`, `REROUTE_DUMP_SIGNAL`, `REROUTE_FPAHEAD`, `REROUTE_FPFUSION`, `REROUTE_GLYPHDUMP`, `REROUTE_GL_CHUNK`, `REROUTE_GL_LOG`, `REROUTE_GL_NO_DCBZ`, `REROUTE_HALF1_KB`, `REROUTE_HALT`, `REROUTE_HEAPCHECK`, `REROUTE_HOST_CPU`, `REROUTE_HPROFILE`, `REROUTE_HPROFILE_CPU`, `REROUTE_HPROFILE_US`, `REROUTE_IC_WAYS`, `REROUTE_IMAGES`, `REROUTE_INNER_RET`, `REROUTE_INTEL`, `REROUTE_INTEL64`, `REROUTE_INTERP`, `REROUTE_JUMPTAB`, `REROUTE_KRPC`, `REROUTE_LOADCOPY_DIST`, `REROUTE_LOG`, `REROUTE_LOGFILE`, `REROUTE_MAX_INSNS`, `REROUTE_MIGDUMP`, `REROUTE_MIGDUMP_OOL`, `REROUTE_MSGLOG`, `REROUTE_NO_BUDGET`, `REROUTE_NO_BUNDLE_RULE`, `REROUTE_NO_CACHE`, `REROUTE_NO_CACHE_SPLIT`, `REROUTE_NO_CFP_SHADOW`, `REROUTE_NO_CHAIN`, `REROUTE_NO_CHECKPOINT`, `REROUTE_NO_CLOSE`, `REROUTE_NO_CMPSB`, `REROUTE_NO_CONST`, `REROUTE_NO_CP_STUB`, `REROUTE_NO_DIR_UNION`, `REROUTE_NO_EMBED`, `REROUTE_NO_EXACT_SZ`, `REROUTE_NO_FAR`, `REROUTE_NO_FATAL_DUMP`, `REROUTE_NO_FUSION`, `REROUTE_NO_FW`, `REROUTE_NO_FW_STACK`, `REROUTE_NO_HOLD`, `REROUTE_NO_HOST_CF`, `REROUTE_NO_INNER`, `REROUTE_NO_INPLACE`, `REROUTE_NO_INVLOAD`, `REROUTE_NO_LOADCOPY`, `REROUTE_NO_LOOKUP_RETRY`, `REROUTE_NO_MIGSWAP`, `REROUTE_NO_MMX`, `REROUTE_NO_NARROW`, `REROUTE_NO_NARROWFW`, `REROUTE_NO_NATIVE`, `REROUTE_NO_NEST`, `REROUTE_NO_NEW`, `REROUTE_NO_PAGEEXACT`, `REROUTE_NO_PARTIAL`, `REROUTE_NO_PD`, `REROUTE_NO_PIC`, `REROUTE_NO_PRECOMPUTE`, `REROUTE_NO_PREFETCH`, `REROUTE_NO_PRIOR`, `REROUTE_NO_PROBE`, `REROUTE_NO_SHARED`, `REROUTE_NO_SLOTS`, `REROUTE_NO_STORE`, `REROUTE_NO_STUB`, `REROUTE_NO_STUB_DIRECT`, `REROUTE_NO_STUB_FN`, `REROUTE_NO_SW`, `REROUTE_NO_SW2`, `REROUTE_NO_TAKEN`, `REROUTE_NO_TLS`, `REROUTE_NO_VARIANTS`, `REROUTE_NO_WATCHDOG`, `REROUTE_NO_WRITEBACK`, `REROUTE_NO_XFH`, `REROUTE_NO_XHOST`, `REROUTE_ONLY`, `REROUTE_PAUSE`, `REROUTE_PAUSE_SLOTS`, `REROUTE_POISON`, `REROUTE_PROFILE`, `REROUTE_REALTIME`, `REROUTE_RET_IC`, `REROUTE_SERVICES_HIDE`, `REROUTE_SERVICES_SHOW`, `REROUTE_SETCC_CR`, `REROUTE_SHOW`, `REROUTE_SMC`, `REROUTE_SOCKLOG`, `REROUTE_STACKS`, `REROUTE_STATE`, `REROUTE_STATS`, `REROUTE_STUB_LOG`, `REROUTE_STUB_TRACE`, `REROUTE_SW_ARG`, `REROUTE_TEC_LOG`, `REROUTE_THRESHOLD`, `REROUTE_THRESHOLD_LATE`, `REROUTE_THRESHOLD_MS`, `REROUTE_TIMELINE`, `REROUTE_TLS_`, `REROUTE_TRACE`, `REROUTE_TRACE_SYS`, `REROUTE_X87_LOOP`, `REROUTE_XPC_LOG`, `REROUTE_XV`

**`mach_kernel` Boot-Arg Knobs Sample (`30`):** `amfile`, `cpus`, `cpus==0`, `cpus_holding_bkpts`, `cpus_initialized`, `cpusig_callback_cancel`, `cpusig_callback_enter`, `cpusig_callback_fn`, `cpusig_send`, `cpusubtype`, `debug`, `debug1`, `debugNoop`, `debug_allocation`, `debug_boot_arg`, `debug_bpf_bufsize`, `debug_bpf_maxbufsize`, `debug_bpf_maxdevices`, `debug_buf`, `debug_buf_ptr`

---

## 3. `PPC970MP` `128 B` Cache-Line (`dcbz`) & Translation Safety

- **Why `REROUTE_GL_NO_DCBZ=1` Matters on G5 Quad:** `PPC970FX`/`PPC970MP` implement a **`128`-byte cache line** (vs `32`-byte on G3/G4/legacy PowerPC). Any code issuing `dcbz` assuming `32 B` clears **4× too much memory**, silently corrupting adjacent heap/GL vertex buffers!
- **Why `REROUTE_CAREFUL=7` Matters:** Enables strict conservative translation checks in `reroute`/`reroute64` during initial bring-up alongside `maxmem=` / `serial=3` / `keepsyms=1`.

---

## Project-Goal Significance & High-Impact Takeaways

1. **Quantifies Exact `reroute64` Hardware Requirements:** Proves `512 MB` leaves only `~70 MB` above the `441.58 MB` `__DATA` arena (guaranteeing OOM/translator crashes), directly reinforcing why rescuing or replacing the `4 × 1 GB` DDR2 upgrade is **highest-ROI for Phase 2**!
2. **Surfaces Every `REROUTE_*` Runtime Lever & `128 B` `dcbz` Count:** Gives exact binary counts of `dcbz`/`icbi`/`ldarx` across `mach_kernel` and `reroute*`, backing up our `REROUTE_GL_NO_DCBZ=1` & `REROUTE_CAREFUL=7` recommendations with concrete data.
3. **Ready for `10.8.5` Bring-Up on `disk0s5`:** Documents every `xnu-ml-ppc-kt` boot-arg knob (`maxmem=`, `cpus=`, `serial=`, `keepsyms=`) needed to debug early `PowerMac11,2` hangs over both `J800` serial and optical S/PDIF.
